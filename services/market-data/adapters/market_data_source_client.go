package adapters

import (
	"context"
	"encoding/json"
	"net/http"
	"strings"
	"time"

	"trader-assistant/market-data/domain"
)

const sourceRequestTimeout = 3 * time.Second

// MarketDataSourceClient asks the running market-data service whether its replay is active (rule 7 of the import).
type MarketDataSourceClient struct {
	baseURL string
	client  *http.Client
}

// NewMarketDataSourceClient points the client at the base URL of market-data, for example http://market-data:8080.
func NewMarketDataSourceClient(baseURL string) *MarketDataSourceClient {
	return &MarketDataSourceClient{baseURL: strings.TrimRight(baseURL, "/"), client: &http.Client{Timeout: sourceRequestTimeout}}
}

// Running tells whether GET /api/v1/source answers a replay of the instrument in the state running or paused: a
// paused replay goes on from its cursor, so its data must not change either. A market-data that does not answer is
// not running.
func (c *MarketDataSourceClient) Running(ctx context.Context, instrument domain.Instrument) (bool, error) {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, c.baseURL+"/api/v1/source", nil)
	if err != nil {
		return false, err
	}
	response, err := c.client.Do(request)
	if err != nil {
		return false, nil //nolint:nilerr // an unreachable market-data is a stopped one, which is what the import needs
	}
	defer func() { _ = response.Body.Close() }()
	if response.StatusCode != http.StatusOK {
		return false, nil
	}
	var source struct {
		Mode       string `json:"mode"`
		Instrument string `json:"instrument"`
		State      string `json:"state"`
	}
	if err := json.NewDecoder(response.Body).Decode(&source); err != nil {
		return false, nil //nolint:nilerr // an answer that is not a source state is not a running replay
	}
	return source.Mode == "replay" && source.Instrument == instrument.String() &&
		(source.State == "running" || source.State == "paused"), nil
}
