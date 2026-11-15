package adapters

import (
	"crypto/rand"
	"fmt"
)

// RandomUUIDs generates random (version 4) UUIDs.
type RandomUUIDs struct{}

// NewRandomUUIDs creates the generator.
func NewRandomUUIDs() *RandomUUIDs { return &RandomUUIDs{} }

// NewID returns a fresh UUID string.
func (*RandomUUIDs) NewID() string {
	var raw [16]byte
	if _, err := rand.Read(raw[:]); err != nil {
		panic(fmt.Sprintf("system random source failed: %v", err))
	}
	raw[6] = raw[6]&0x0f | 0x40
	raw[8] = raw[8]&0x3f | 0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", raw[0:4], raw[4:6], raw[6:8], raw[8:10], raw[10:16])
}
