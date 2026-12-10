"""Sketch: multinomial naive Bayes tagger over note tokens (Laplace smoothing). Not wired into the CLI yet."""
import math
import re
from collections import Counter, defaultdict

TOKEN = re.compile(r"[a-z]+")


def tokens(note):
    return TOKEN.findall(note.lower())


class NaiveBayes:
    def __init__(self, alpha=1.0):
        self.alpha = alpha

    def fit(self, notes, labels):
        self.prior = Counter(labels)
        self.words = defaultdict(Counter)
        for note, label in zip(notes, labels):
            self.words[label].update(tokens(note))
        self.vocab = {w for counts in self.words.values() for w in counts}
        self.n = len(labels)
        return self

    def predict(self, note):
        best, best_score = None, -math.inf
        for label, count in self.prior.items():
            words = self.words[label]
            total = sum(words.values()) + self.alpha * len(self.vocab)
            score = math.log(count / self.n)
            for word in tokens(note):
                score += math.log((words[word] + self.alpha) / total)
            if score > best_score:
                best, best_score = label, score
        return best
