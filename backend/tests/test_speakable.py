from app.speakable import to_speakable


def test_card_ending_is_read_digit_by_digit():
    assert to_speakable("It ends in 4821.", "en-GB") == "It ends in four, eight, two, one."


def test_grouped_numbers_and_german_digits():
    assert to_speakable("1234 5678", "de-DE") == (
        "eins, zwei, drei, vier, fünf, sechs, sieben, acht"
    )


def test_small_numbers_times_and_prices_are_left_to_tts():
    for text in ["I have 2 cats.", "At 10:30, please.", "It costs 12.50.", "Room 12"]:
        assert to_speakable(text, "en-US") == text


def test_uk_postcode():
    assert to_speakable("My postcode is SW1A 1AA", "en-GB") == ("My postcode is S W one A, one A A")
