package adapters

import (
	"errors"
	"fmt"
	"os"
	"strings"

	"github.com/twmb/franz-go/pkg/kgo"
	"github.com/twmb/franz-go/pkg/sasl/scram"
)

// KafkaCredentials is the SCRAM-SHA-512 account of the service. The zero value means "no authentication",
// which only a broker without SASL accepts (unit tests and local experiments).
type KafkaCredentials struct {
	username string
	password string
}

// NewKafkaCredentials reads the password from passwordFile. Both arguments empty gives no credentials;
// one of them empty is a configuration error.
func NewKafkaCredentials(username, passwordFile string) (KafkaCredentials, error) {
	if username == "" && passwordFile == "" {
		return KafkaCredentials{}, nil
	}
	if username == "" || passwordFile == "" {
		return KafkaCredentials{}, errors.New("kafka credentials: KAFKA_USERNAME and KAFKA_PASSWORD_FILE must be set together")
	}
	raw, err := os.ReadFile(passwordFile)
	if err != nil {
		return KafkaCredentials{}, fmt.Errorf("kafka credentials: read password file: %w", err)
	}
	password := strings.TrimSpace(string(raw))
	if password == "" {
		return KafkaCredentials{}, errors.New("kafka credentials: the password file is empty")
	}
	return KafkaCredentials{username: username, password: password}, nil
}

// clientOptions are the franz-go options that authenticate a client; none without credentials.
func (c KafkaCredentials) clientOptions() []kgo.Opt {
	if c.username == "" {
		return nil
	}
	return []kgo.Opt{kgo.SASL(scram.Auth{User: c.username, Pass: c.password}.AsSha512Mechanism())}
}
