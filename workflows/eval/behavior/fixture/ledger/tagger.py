"""Keyword tagger: guesses a category from a transaction note."""
KEYWORDS = {
    "food": ["grocer", "market", "bakery", "pizza", "cafe", "restaurant", "sushi", "burger"],
    "transport": ["bus", "train", "taxi", "uber", "fuel", "parking", "metro"],
    "home": ["rent", "ikea", "plumber", "electric", "water bill", "furniture"],
    "fun": ["cinema", "concert", "steam", "netflix", "museum", "bar"],
    "health": ["pharmacy", "doctor", "dentist", "gym", "clinic"],
}


def tag(note):
    text = note.lower()
    for category, words in KEYWORDS.items():
        if any(word in text for word in words):
            return category
    return "other"
