package domain

import "testing"

func TestParseVolumeRoundTrips(t *testing.T) {
	cases := map[string]string{"137": "137", "12.5": "12.5", "0": "0", "3.10": "3.1", "0.00000001": "0.00000001"}
	for text, want := range cases {
		volume, err := ParseVolume(text)
		if err != nil || !volume.IsPresent() || volume.String() != want {
			t.Errorf("%s: %v %q", text, err, volume.String())
		}
	}
}

func TestParseVolumeRejectsInvalidText(t *testing.T) {
	for _, text := range []string{"", "-1", "+1", "abc", "1.123456789", "1e3"} {
		if _, err := ParseVolume(text); err == nil {
			t.Errorf("%q must be rejected", text)
		}
	}
}

func TestAbsentVolumeHasNoText(t *testing.T) {
	if NoVolume().IsPresent() || NoVolume().String() != "" {
		t.Error("an absent volume has no value")
	}
}

func TestVolumePlusNeedsBothPresent(t *testing.T) {
	two, _ := ParseVolume("2")
	half, _ := ParseVolume("0.5")
	if sum := two.Plus(half); !sum.IsPresent() || sum.String() != "2.5" {
		t.Errorf("sum %q", sum.String())
	}
	if two.Plus(NoVolume()).IsPresent() || NoVolume().Plus(two).IsPresent() {
		t.Error("a sum with an absent volume is absent")
	}
}
