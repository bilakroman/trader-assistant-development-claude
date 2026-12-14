package application

import (
	"bytes"
	"context"
	"errors"
	"log/slog"
	"strings"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

// patience is how long a test waits for something that must happen, and settle for something that must not.
const (
	patience = 5 * time.Second
	settle   = 20 * time.Millisecond
)

// resumableFeed serves candles from the requested time, reading ahead into a buffer as the replay feed does, and ends
// like it: after the last candle, or when its context ends.
type resumableFeed struct {
	candles []domain.Candle
	froms   chan time.Time
}

func newResumableFeed(candles []domain.Candle) *resumableFeed {
	return &resumableFeed{candles: candles, froms: make(chan time.Time, 16)}
}

func (f *resumableFeed) Err() error { return nil }

func (f *resumableFeed) Live(ctx context.Context, from time.Time) <-chan domain.Candle {
	f.froms <- from
	out := make(chan domain.Candle, maxBatchCandles*3)
	go func() {
		defer close(out)
		for _, candle := range f.candles {
			if candle.OpenTime().Before(from) {
				continue
			}
			select {
			case out <- candle:
			case <-ctx.Done():
				return
			}
		}
	}()
	return out
}

// gatedPublisher records like recordingPublisher, and holds each request until the test lets it go.
type gatedPublisher struct {
	recordingPublisher
	entered chan []domain.Candle
	release chan struct{}
}

func newGatedPublisher() *gatedPublisher {
	return &gatedPublisher{entered: make(chan []domain.Candle, 1024), release: make(chan struct{})}
}

func (p *gatedPublisher) PublishAll(ctx context.Context, candles []domain.Candle) error {
	p.entered <- candles
	<-p.release
	return p.recordingPublisher.PublishAll(ctx, candles)
}

// open lets every request from now on pass at once.
func (p *gatedPublisher) open() { close(p.release) }

type pauseFixture struct {
	feed      *resumableFeed
	publisher *gatedPublisher
	status    *SourceStatus
	control   *ReplayControl
	logs      *bytes.Buffer
	stop      context.CancelFunc
	done      chan error
}

func startPausable(t *testing.T, count int) *pauseFixture {
	t.Helper()
	logs := &bytes.Buffer{}
	f := &pauseFixture{
		feed: newResumableFeed(histdataRange(t, count)), publisher: newGatedPublisher(),
		status: newStatus(t, "replay"), logs: logs, done: make(chan error, 1),
	}
	f.control = NewReplayControl(f.status, slog.New(slog.NewTextHandler(logs, nil)))
	ingestor, err := NewCandleIngestor(f.feed, fixedStartup{next: testStart}, newFakeStore(), f.publisher, NewSequenceCounters(),
		newRecordingMetrics(), testServed(t, "M3", "M5", "H1"), f.status, f.control, testLogger())
	if err != nil {
		t.Fatal(err)
	}
	if err := ingestor.Prepare(context.Background()); err != nil {
		t.Fatal(err)
	}
	ctx, stop := context.WithCancel(context.Background())
	f.stop = stop
	t.Cleanup(stop)
	go func() { f.done <- ingestor.Run(ctx) }()
	return f
}

func histdataRange(t *testing.T, count int) []domain.Candle {
	t.Helper()
	minutes := make([]int, count)
	for minute := range minutes {
		minutes[minute] = minute
	}
	return histdataMinutes(t, minutes...)
}

func (f *pauseFixture) awaitPublishing(t *testing.T) {
	t.Helper()
	select {
	case <-f.publisher.entered:
	case <-time.After(patience):
		t.Fatal("nothing was published")
	}
}

type answer struct {
	snapshot SourceSnapshot
	err      error
}

// pauseWhilePublishing asks for a pause while a request to the broker is in hand and returns where its answer comes.
func (f *pauseFixture) pauseWhilePublishing(t *testing.T) <-chan answer {
	t.Helper()
	f.awaitPublishing(t)
	answers := make(chan answer, 1)
	go func() {
		snapshot, err := f.control.Pause("test-id")
		answers <- answer{snapshot, err}
	}()
	select {
	case got := <-answers:
		t.Fatalf("answered with a publication in hand: %+v", got)
	case <-time.After(settle):
	}
	return answers
}

func await(t *testing.T, answers <-chan answer) answer {
	t.Helper()
	select {
	case got := <-answers:
		return got
	case <-time.After(patience):
		t.Fatal("no answer")
		return answer{}
	}
}

func (f *pauseFixture) awaitEnd(t *testing.T) {
	t.Helper()
	select {
	case err := <-f.done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(patience):
		t.Fatal("the ingestion did not end")
	}
}

func (f *pauseFixture) awaitFinished(t *testing.T) {
	t.Helper()
	f.awaitEnd(t)
	if state := f.status.Snapshot().State; state != "finished" {
		t.Fatalf("state %s", state)
	}
}

func TestRule10PauseAnswersAfterTheAllVersionsOfTheLastMinuteAndNothingFollows(t *testing.T) {
	f := startPausable(t, 500)
	answers := f.pauseWhilePublishing(t)
	f.publisher.open()

	got := await(t, answers)
	published := len(f.publisher.published)

	if got.err != nil || got.snapshot.State != "paused" {
		t.Fatalf("%+v", got)
	}
	last := f.publisher.published[published-1]
	lastMinute := testStart
	for _, candle := range f.publisher.published {
		if candle.Timeframe().String() == "M1" {
			lastMinute = candle.OpenTime()
		}
	}
	if got.snapshot.CursorTime != lastMinute.Format(OpenTimeLayout) || last.Timeframe().String() != "H1" {
		t.Errorf("cursor %s, last M1 %s, last version %s", got.snapshot.CursorTime, lastMinute, last.Timeframe())
	}
	time.Sleep(settle)
	if len(f.publisher.published) != published || f.status.Snapshot().CursorTime != got.snapshot.CursorTime {
		t.Error("nothing is published and the cursor stays while paused")
	}
}

func TestRule10ResumeContinuesWithTheNextCandleWithoutGapOrRepeatOfSequence(t *testing.T) {
	f := startPausable(t, 500)
	answers := f.pauseWhilePublishing(t)
	f.publisher.open()
	await(t, answers)
	<-f.feed.froms

	if _, err := f.control.Resume("test-id"); err != nil {
		t.Fatal(err)
	}
	f.awaitFinished(t)

	resumedFrom := <-f.feed.froms
	if resumedFrom.Equal(testStart) {
		t.Error("the feed is taken up after the last published candle")
	}
	minutes := 0
	sequences := map[domain.StreamKey]uint64{}
	for _, candle := range f.publisher.published {
		key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
		if candle.Sequence() != sequences[key]+1 {
			t.Fatalf("%s: sequence %d after %d", key, candle.Sequence(), sequences[key])
		}
		sequences[key] = candle.Sequence()
		if candle.Timeframe().String() == "M1" {
			if !candle.OpenTime().Equal(testStart.Add(time.Duration(minutes) * time.Minute)) {
				t.Fatalf("minute %d published at %s", minutes, candle.OpenTime())
			}
			minutes++
		}
	}
	if minutes != 500 {
		t.Errorf("%d of 500 minutes published", minutes)
	}
}

func TestRule10APauseHoldsBackTheEndOfTheData(t *testing.T) {
	f := startPausable(t, 2)
	answers := f.pauseWhilePublishing(t)
	f.publisher.open()

	got := await(t, answers)

	if got.err != nil || got.snapshot.State != "paused" {
		t.Fatalf("%+v", got)
	}
	time.Sleep(settle)
	closed := 0
	for _, candle := range f.publisher.published {
		if candle.Timeframe().String() == "H1" && candle.IsClosed() {
			closed++
		}
	}
	if closed != 0 || f.status.Snapshot().State != "paused" {
		t.Errorf("the pending aggregates are not closed while paused: %d closed", closed)
	}
	if _, err := f.control.Resume("test-id"); err != nil {
		t.Fatal(err)
	}
	f.awaitFinished(t)
}

func TestRule10APauseThatLosesTheRaceWithTheEndIsRefused(t *testing.T) {
	f := startPausable(t, 1)
	f.awaitPublishing(t)
	f.publisher.release <- struct{}{}
	// The second request is the flush of the end of the data.
	answers := f.pauseWhilePublishing(t)
	f.publisher.open()

	got := await(t, answers)

	if !errors.Is(got.err, ErrReplayFinished) {
		t.Fatalf("%+v", got)
	}
	f.awaitFinished(t)
}

func TestRule10AStopWhilePausedEndsTheIngestion(t *testing.T) {
	f := startPausable(t, 500)
	answers := f.pauseWhilePublishing(t)
	f.publisher.open()
	await(t, answers)

	f.stop()

	f.awaitEnd(t)
	if f.status.Snapshot().State != "paused" {
		t.Error("a stop does not finish the replay")
	}
}

func TestRule10EachPauseAndResumeIsLoggedOnceWithTheCorrelationID(t *testing.T) {
	logs := &bytes.Buffer{}
	control := NewReplayControl(newStatus(t, "replay"), slog.New(slog.NewTextHandler(logs, nil)))

	for _, step := range []func(string) (SourceSnapshot, error){control.Pause, control.Pause, control.Resume, control.Resume} {
		if _, err := step("abc-123"); err != nil {
			t.Fatal(err)
		}
	}

	if strings.Count(logs.String(), "replay paused") != 1 || strings.Count(logs.String(), "replay resumed") != 1 ||
		strings.Count(logs.String(), "correlation_id=abc-123") != 2 || strings.Contains(logs.String(), "level=DEBUG") {
		t.Errorf("%s", logs)
	}
}

func TestRule10AGeneratorAndAFinishedReplayCannotBePausedOrResumed(t *testing.T) {
	finished := newStatus(t, "replay")
	finished.Finish()
	cases := map[string]struct {
		status *SourceStatus
		want   error
	}{"generator": {newStatus(t, "generator"), ErrNotReplay}, "finished": {finished, ErrReplayFinished}}

	for name, c := range cases {
		control := NewReplayControl(c.status, testLogger())
		if _, err := control.Pause("id"); !errors.Is(err, c.want) {
			t.Errorf("%s pause: %v", name, err)
		}
		if _, err := control.Resume("id"); !errors.Is(err, c.want) {
			t.Errorf("%s resume: %v", name, err)
		}
	}
}

func TestANextRunWaitsForTheResumeAndARunStopsWorkingAfterAPause(t *testing.T) {
	control := NewReplayControl(newStatus(t, "replay"), testLogger())
	run, err := control.NextRun(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if _, err := control.Pause("id"); err != nil {
		t.Fatal(err)
	}

	ran, err := run.Do(func() error { t.Error("no work after a pause"); return nil })
	if ran || err != nil || run.Context().Err() == nil {
		t.Errorf("ran=%v err=%v context=%v", ran, err, run.Context().Err())
	}
	run.Close()

	opened := make(chan *FeedRun, 1)
	go func() {
		next, err := control.NextRun(context.Background())
		if err == nil {
			opened <- next
		}
	}()
	select {
	case <-opened:
		t.Fatal("no run while paused")
	case <-time.After(settle):
	}
	if _, err := control.Resume("id"); err != nil {
		t.Fatal(err)
	}
	select {
	case next := <-opened:
		next.Close()
	case <-time.After(patience):
		t.Fatal("no run after the resume")
	}
}

func TestANextRunFailsWhenItsContextEnds(t *testing.T) {
	control := NewReplayControl(newStatus(t, "replay"), testLogger())
	ctx, cancel := context.WithCancel(context.Background())
	cancel()

	_, err := control.NextRun(ctx)

	if !errors.Is(err, context.Canceled) {
		t.Errorf("%v", err)
	}
}
