//go:build integration

package integration

import (
	"context"
	"testing"
	"time"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

func sourcedCandle(t *testing.T, source domain.Source, sequence uint64, volume string) domain.Candle {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	timeframe, _ := domain.NewTimeframe("M1")
	price, _ := domain.NewPrice(108000)
	parts := domain.CandleParts{
		Instrument: instrument, Timeframe: timeframe, OpenTime: time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC),
		Open: price, High: price, Low: price, Close: price, Closed: true, Source: source,
	}
	if volume != "" {
		parts.Volume, _ = domain.ParseVolume(volume)
	}
	candle, err := domain.NewCandle(parts)
	if err != nil {
		t.Fatal(err)
	}
	versioned, err := candle.WithSequence(sequence)
	if err != nil {
		t.Fatal(err)
	}
	return versioned
}

func TestPostgresStoreKeepsSourcesApartAndSequencesAcrossErasing(t *testing.T) {
	ctx := context.Background()
	schema := isolatedSchema(t)
	synthetic, histdata := openStoreOf(t, schema, domain.SourceSynthetic), openStoreOf(t, schema, domain.SourceHistdata)
	if err := adapters.NewPostgresMigrator(synthetic).Apply(ctx); err != nil {
		t.Fatal(err)
	}
	if err := synthetic.Save(ctx, sourcedCandle(t, domain.SourceSynthetic, 5, "")); err != nil {
		t.Fatal(err)
	}
	if err := histdata.Save(ctx, sourcedCandle(t, domain.SourceHistdata, 6, "12.5")); err != nil {
		t.Fatal(err)
	}
	instrument, _ := domain.NewInstrument("EURUSD")
	timeframe, _ := domain.NewTimeframe("M1")
	key := domain.NewStreamKey(instrument, timeframe)
	query, _ := application.NewCandleQuery(application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1"})

	fromSynthetic, errSynthetic := synthetic.Query(ctx, query)
	fromHistdata, errHistdata := histdata.Query(ctx, query)

	if errSynthetic != nil || errHistdata != nil || len(fromSynthetic) != 1 || len(fromHistdata) != 1 {
		t.Fatalf("each store reads its own source: %v %v %d %d", errSynthetic, errHistdata, len(fromSynthetic), len(fromHistdata))
	}
	if fromSynthetic[0].Source() != domain.SourceSynthetic || fromSynthetic[0].Volume().IsPresent() ||
		fromHistdata[0].Source() != domain.SourceHistdata || fromHistdata[0].Volume().String() != "12.5" {
		t.Errorf("source and volume survive the round trip: %+v %+v", fromSynthetic[0], fromHistdata[0])
	}
	for name, store := range map[string]*adapters.PostgresCandleStore{"synthetic": synthetic, "histdata": histdata} {
		if highest, err := store.MaxSequence(ctx, key); err != nil || highest != 6 {
			t.Errorf("%s: the sequence is shared by all sources of the key: %d %v", name, highest, err)
		}
	}
	following, err := histdata.Following(ctx, key, time.Time{}, 10)
	if err != nil || len(following) != 1 {
		t.Errorf("following: %v %d", err, len(following))
	}

	if err := histdata.EraseInstrument(ctx, instrument); err != nil {
		t.Fatal(err)
	}

	if erased, _ := histdata.Query(ctx, query); len(erased) != 0 {
		t.Error("the erased source has no candles left")
	}
	if kept, _ := synthetic.Query(ctx, query); len(kept) != 1 {
		t.Error("erasing a replay never touches the generator's candles")
	}
	if highest, _ := histdata.MaxSequence(ctx, key); highest != 6 {
		t.Errorf("erasing keeps the sequences: %d", highest)
	}
}
