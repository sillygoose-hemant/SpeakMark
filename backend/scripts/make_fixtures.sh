#!/usr/bin/env bash
# Generates synthetic speech fixtures (16 kHz mono WAV) with macOS `say`.
# Real pilot recordings (with consent) go in a separate folder; see docs/EVALUATION.md.
set -euo pipefail
OUT="${1:-$(dirname "$0")/../tests/fixtures}"
mkdir -p "$OUT"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mk() { # name voice rate text
  say -v "$2" -r "$3" -o "$TMP/$1.aiff" "$4"
  afconvert -f WAVE -d LEI16@16000 -c 1 "$TMP/$1.aiff" "$OUT/$1.wav"
}

# Phase 2: an IVR prompt and a person asking "How are you?"
mk ivr_en Daniel 185 "Welcome to Northbank. For balances, press 1. For cards, press 3. To report fraud, press 7."
mk how_are_you_en "Flo (English (UK))" 175 "How are you?"
mk ivr_de Anna 180 "Willkommen bei der Northbank. Für den Kontostand drücken Sie die 1. Für Karten die 3."
mk wie_geht_de "Flo (German (Germany))" 170 "Wie geht es Ihnen?"

# Phase 3: three speakers, six turns each, for clustering
lines=("Good morning, thanks for coming in." "Can you tell me more about that?" "Let me check the computer." "That sounds fine to me." "Shall we book another visit?" "I will write that down now.")
i=0
for v in Daniel "Flo (English (UK))" Fred; do
  i=$((i + 1)); n=0
  for l in "${lines[@]}"; do
    n=$((n + 1)); mk "spk${i}_${n}" "$v" $((160 + n * 8)) "$l"
  done
done

# Phase 3/4: a synthetic "owner" (Aman) — trigger sounds and words at varied rates
for r in 140 160 180 200 220 190; do
  mk "owner_A_$r" Aman "$r" "ah"
  mk "owner_K_$r" Aman "$r" "kay"
  mk "owner_M_$r" Aman "$r" "em"
  mk "owner_U_$r" Aman "$r" "you"
done
for w in yes no good help thanks; do mk "owner_word_$w" Aman 170 "$w"; done
mk owner_phrase_1 Aman 170 "Hello, my name is Aman."
mk owner_phrase_2 Aman 170 "I would like a cup of tea."
mk owner_phrase_3 Aman 170 "Thank you very much."
mk owner_simple_me_good Aman 165 "me good"

# Browser test helpers
ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=660:duration=0.4" -ac 1 -b:a 48k "$OUT/beep.mp3"
ffmpeg -loglevel error -y -f lavfi -t 1.5 -i anullsrc=r=16000:cl=mono -i "$OUT/how_are_you_en.wav" -f lavfi -t 3 -i anullsrc=r=16000:cl=mono \
  -filter_complex "[0][1][2]concat=n=3:v=0:a=1" -ar 16000 -ac 1 -c:a pcm_s16le "$OUT/how_are_you_padded.wav"
echo "fixtures in $OUT"
