import re
from pathlib import Path
from typing import Any
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

SENTIMENT_CLASSES = ["negative", "neutral", "positive"]
MIN_CONFIDENCE_THRESHOLD = 0.50


def clean_review_text(text: str) -> str:
    """Normalise review text for TF-IDF sentiment classification."""
    if not text:
        return ""
    cleaned = text.lower().strip()
    cleaned = re.sub(r"[^a-z0-9\s\.\!\?']", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def rating_to_sentiment(rating: float) -> str:
    """Map a 1-5 star rating to positive, neutral, or negative."""
    if rating >= 4.0:
        return "positive"
    if rating <= 2.0:
        return "negative"
    return "neutral"


class SentimentModelBundle:
    """Simple TF-IDF + Logistic Regression sentiment classifier."""

    def __init__(self, pipeline: Pipeline | None = None):
        self.pipeline = pipeline or Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=5000, stop_words="english")),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ])

    def train_and_evaluate(
        self,
        texts: list[str],
        labels: list[str],
        product_ids: list[Any] | None = None,
        test_size: float = 0.25,
    ) -> dict[str, Any]:
        """Train Logistic Regression vs Naive Bayes baseline on a held-out split."""
        cleaned = [clean_review_text(t) for t in texts]

        use_group_split = (
            product_ids is not None
            and len(set(product_ids)) >= 4
            and len(cleaned) >= 8
        )
        if use_group_split:
            splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=42)
            train_idx, test_idx = next(splitter.split(cleaned, labels, groups=product_ids))
            X_train = [cleaned[i] for i in train_idx]
            X_test = [cleaned[i] for i in test_idx]
            y_train = [labels[i] for i in train_idx]
            y_test = [labels[i] for i in test_idx]
            split_strategy = "product_aware_group_split"
        else:
            stratify = labels if len(set(labels)) > 1 and min(labels.count(c) for c in set(labels)) >= 2 else None
            X_train, X_test, y_train, y_test = train_test_split(
                cleaned, labels, test_size=test_size, random_state=42, stratify=stratify
            )
            split_strategy = "stratified_random_split"

        baseline = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=5000, stop_words="english")),
            ("clf", MultinomialNB()),
        ])
        baseline.fit(X_train, y_train)
        base_preds = baseline.predict(X_test)
        base_macro_f1 = round(float(f1_score(y_test, base_preds, average="macro", zero_division=0)), 4)

        self.pipeline.fit(X_train, y_train)
        preds = self.pipeline.predict(X_test)
        macro_f1 = round(float(f1_score(y_test, preds, average="macro", zero_division=0)), 4)

        present_labels = [c for c in SENTIMENT_CLASSES if c in set(y_test) | set(preds)]
        report = classification_report(
            y_test, preds, labels=present_labels, output_dict=True, zero_division=0
        )
        cm = confusion_matrix(y_test, preds, labels=present_labels).tolist()

        errors = []
        for text_val, true_lbl, pred_lbl in zip(X_test, y_test, preds):
            if true_lbl != pred_lbl and len(errors) < 5:
                errors.append({"text": text_val, "actual": true_lbl, "predicted": pred_lbl})

        return {
            "split_strategy": split_strategy,
            "train_size": len(X_train),
            "test_size": len(X_test),
            "baseline_model": "tfidf_multinomial_nb",
            "baseline_macro_f1": base_macro_f1,
            "final_model": "tfidf_logistic_regression",
            "final_macro_f1": macro_f1,
            "labels": present_labels,
            "confusion_matrix": cm,
            "classification_report": report,
            "error_examples": errors,
        }

    def predict(self, review_text: str) -> dict[str, Any]:
        """Predict sentiment class and probability confidence for one review."""
        cleaned = clean_review_text(review_text)
        probs = self.pipeline.predict_proba([cleaned])[0]
        classes = list(self.pipeline.classes_)
        best_idx = int(np.argmax(probs))
        sentiment = str(classes[best_idx])
        confidence = round(float(probs[best_idx]), 4)
        return {
            "sentiment": sentiment,
            "confidence": confidence,
            "is_low_confidence": confidence < MIN_CONFIDENCE_THRESHOLD,
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.pipeline, path)

    @classmethod
    def load(cls, path: Path) -> "SentimentModelBundle":
        pipeline = joblib.load(path)
        return cls(pipeline=pipeline)
