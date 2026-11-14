package domain

import (
	"fmt"
	kgo "github.com/twmb/franz-go/pkg/kgo"
	"trader-assistant/fixture/internal/adapters"
)

var _ = fmt.Sprint
var _ = kgo.NewClient
var _ = adapters.Publish
