package domain

import "testing"

func TestNewPriceRejectsNonPositive(t *testing.T) {
	for _, points := range []int64{0, -1} {
		if _, err := NewPrice(points); err == nil {
			t.Errorf("NewPrice(%d) must fail", points)
		}
	}
}

func TestPriceRendersFiveDecimals(t *testing.T) {
	cases := map[int64]string{108000: "1.08000", 108342: "1.08342", 5: "0.00005", 1234567: "12.34567"}
	for points, want := range cases {
		price, err := NewPrice(points)
		if err != nil {
			t.Fatal(err)
		}
		if got := price.String(); got != want {
			t.Errorf("points %d: got %s, want %s", points, got, want)
		}
		if price.Points() != points {
			t.Errorf("Points() = %d, want %d", price.Points(), points)
		}
	}
}

func TestParsePrice(t *testing.T) {
	cases := map[string]int64{"1.08000": 108000, "1.0800": 108000, "2": 200000, "0.00001": 1, "1.034020": 103402, "1.0340200000": 103402}
	for text, want := range cases {
		price, err := ParsePrice(text)
		if err != nil || price.Points() != want {
			t.Errorf("%s: %v %v", text, price, err)
		}
	}
	for _, text := range []string{"", "x", "1.000001", "-1.0", "0"} {
		if _, err := ParsePrice(text); err == nil {
			t.Errorf("%q must be rejected", text)
		}
	}
}
