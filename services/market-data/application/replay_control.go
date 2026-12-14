package application

import (
	"context"
	"errors"
	"log/slog"
	"sync"
)

// The errors that make a pause or a resume impossible (streams.md, candles rule 10).
var (
	// ErrNotReplay means the source is the generator, which cannot be paused.
	ErrNotReplay = errors.New("only a replay can be paused or resumed")
	// ErrReplayFinished means the replay published its last candle, so there is nothing to pause or resume.
	ErrReplayFinished = errors.New("the replay has finished")
)

// ReplayControl pauses and resumes the publication of the source. The ingestion takes one FeedRun at a time and does
// every store and publish through it; a pause ends the run and returns only when the work of the run in hand is done,
// so nothing more is published until a resume opens the next run. The pause is held in memory only.
type ReplayControl struct {
	status *SourceStatus
	logger *slog.Logger

	// command serialises Pause and Resume, so that a resume cannot overtake a pause that is still waiting.
	command sync.Mutex
	// work is held while a run publishes.
	work sync.Mutex

	// state guards the fields below; it is never held while waiting.
	state   sync.Mutex
	paused  bool
	stop    context.CancelFunc
	resumed chan struct{}
}

// NewReplayControl creates the control of a source that is not paused.
func NewReplayControl(status *SourceStatus, logger *slog.Logger) *ReplayControl {
	return &ReplayControl{status: status, logger: logger}
}

// Pause stops the publication at the boundary of the work in hand and returns the state of the source. It is
// idempotent. correlationID identifies the request in the log.
func (c *ReplayControl) Pause(correlationID string) (SourceSnapshot, error) {
	c.command.Lock()
	defer c.command.Unlock()
	if err := c.available(); err != nil {
		return SourceSnapshot{}, err
	}
	if c.isPaused() {
		return c.status.Snapshot(), nil
	}
	c.interrupt()
	// Waits for the work in hand. The run is cancelled, so no later work of it starts.
	c.work.Lock()
	defer c.work.Unlock()
	// The work waited for may have been the end of the data: then the replay is finished and cannot be paused.
	if err := c.available(); err != nil {
		c.release()
		return SourceSnapshot{}, err
	}
	c.status.Pause()
	snapshot := c.status.Snapshot()
	c.logger.Info("replay paused", "correlation_id", correlationID, "cursor_time", snapshot.CursorTime)
	return snapshot, nil
}

// Resume lets the publication go on with the candle after the last published one and returns the state of the
// source. It is idempotent.
func (c *ReplayControl) Resume(correlationID string) (SourceSnapshot, error) {
	c.command.Lock()
	defer c.command.Unlock()
	if err := c.available(); err != nil {
		return SourceSnapshot{}, err
	}
	if !c.isPaused() {
		return c.status.Snapshot(), nil
	}
	c.status.Resume()
	snapshot := c.status.Snapshot()
	c.logger.Info("replay resumed", "correlation_id", correlationID, "cursor_time", snapshot.CursorTime)
	c.release()
	return snapshot, nil
}

// NextRun waits while the source is paused and opens the next run; it fails only when ctx ends.
func (c *ReplayControl) NextRun(ctx context.Context) (*FeedRun, error) {
	for {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		c.state.Lock()
		if !c.paused {
			runContext, stop := context.WithCancel(ctx)
			c.stop = stop
			c.state.Unlock()
			return &FeedRun{control: c, ctx: runContext, stop: stop}, nil
		}
		resumed := c.resumed
		c.state.Unlock()
		select {
		case <-resumed:
		case <-ctx.Done():
		}
	}
}

func (c *ReplayControl) available() error {
	if !c.status.EndsWithData() {
		return ErrNotReplay
	}
	if c.status.Finished() {
		return ErrReplayFinished
	}
	return nil
}

func (c *ReplayControl) isPaused() bool {
	c.state.Lock()
	defer c.state.Unlock()
	return c.paused
}

func (c *ReplayControl) interrupt() {
	c.state.Lock()
	defer c.state.Unlock()
	c.paused = true
	c.resumed = make(chan struct{})
	if c.stop != nil {
		c.stop()
	}
}

func (c *ReplayControl) release() {
	c.state.Lock()
	defer c.state.Unlock()
	c.paused = false
	close(c.resumed)
}

// FeedRun is the publication between two pauses: its context ends with a pause, or with the service.
type FeedRun struct {
	control *ReplayControl
	ctx     context.Context
	stop    context.CancelFunc
}

// Context is the context the feed of the run lives in.
func (r *FeedRun) Context() context.Context {
	return r.ctx
}

// Do runs work unless the run is over, and reports whether it ran. A pause waits for work that has started.
func (r *FeedRun) Do(work func() error) (bool, error) {
	r.control.work.Lock()
	defer r.control.work.Unlock()
	if r.ctx.Err() != nil {
		return false, nil
	}
	return true, work()
}

// Close releases the context of the run.
func (r *FeedRun) Close() {
	r.stop()
}
