"""Hybrid Local ML Classifier: Deterministic Merchant Rules + Pure-Python TF-IDF/Naive Bayes."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Optional

from src.core.bank_csv_parser import normalize_merchant_text
from src.core.ledger_db import LedgerDatabase
from src.models.expense_models import (
    ClassificationSource,
    MerchantRule,
    PredictionResult,
)


_STOP_TOKENS = {
    "THE", "AND", "FOR", "INC", "LLC", "LTD", "CO", "CORP", "USA", "US", "COM",
    "POS", "DEBIT", "CREDIT", "CARD", "PURCHASE", "PAYMENT", "ONLINE", "STORE",
}


def tokenize_description(text: str) -> list[str]:
    """Extract clean lowercase unigrams and bigrams from normalized merchant text."""
    normalized = normalize_merchant_text(text)
    raw_tokens = re.findall(r"[A-Za-z0-9]+", normalized.lower())
    unigrams = [
        tok for tok in raw_tokens
        if len(tok) >= 2 and not tok.isdigit() and tok.upper() not in _STOP_TOKENS
    ]
    if not unigrams:
        return []

    bigrams = [f"{unigrams[i]}_{unigrams[i + 1]}" for i in range(len(unigrams) - 1)]
    return unigrams + bigrams


class LocalExpenseClassifier:
    """100% offline TF-IDF weighted Multinomial Naive Bayes classifier with rule precedence."""

    def __init__(self, alpha: float = 0.75) -> None:
        self.alpha = float(alpha)
        self._is_trained = False
        self._sample_count = 0
        self._vocab: set[str] = set()
        self._idf: dict[str, float] = {}
        self._classes: list[str] = []
        self._class_log_priors: dict[str, float] = {}
        self._class_token_log_probs: dict[str, dict[str, float]] = {}
        self._class_default_log_prob: dict[str, float] = {}

    def fit(self, samples: list[tuple[str, str]]) -> dict[str, int]:
        """Train the TF-IDF + Multinomial Naive Bayes model on (text, category) pairs."""
        cleaned_docs: list[tuple[list[str], str]] = []
        for text, category in samples:
            cat = (category or "").strip()
            if not cat or cat == "Uncategorized":
                continue
            tokens = tokenize_description(text)
            if tokens:
                cleaned_docs.append((tokens, cat))

        if not cleaned_docs:
            self._is_trained = False
            self._sample_count = 0
            self._vocab.clear()
            self._idf.clear()
            self._classes.clear()
            self._class_log_priors.clear()
            self._class_token_log_probs.clear()
            self._class_default_log_prob.clear()
            return {"sample_count": 0, "category_count": 0, "vocab_size": 0}

        num_docs = len(cleaned_docs)
        doc_freq: Counter[str] = Counter()
        class_doc_counts: Counter[str] = Counter()

        for tokens, cat in cleaned_docs:
            class_doc_counts[cat] += 1
            for unique_tok in set(tokens):
                doc_freq[unique_tok] += 1

        vocab = set(doc_freq.keys())
        vocab_size = len(vocab)
        idf = {
            tok: math.log((1.0 + num_docs) / (1.0 + df)) + 1.0
            for tok, df in doc_freq.items()
        }

        # Accumulate TF-IDF weights per class
        class_tfidf_weights: dict[str, defaultdict[str, float]] = {
            cat: defaultdict(float) for cat in class_doc_counts
        }
        class_total_weights: dict[str, float] = {cat: 0.0 for cat in class_doc_counts}

        for tokens, cat in cleaned_docs:
            tf_counts = Counter(tokens)
            for tok, count in tf_counts.items():
                weight = (1.0 + math.log(count)) * idf[tok]
                class_tfidf_weights[cat][tok] += weight
                class_total_weights[cat] += weight

        self._classes = sorted(class_doc_counts.keys())
        self._vocab = vocab
        self._idf = idf
        self._sample_count = num_docs
        self._class_log_priors = {
            cat: math.log(class_doc_counts[cat] / num_docs)
            for cat in self._classes
        }

        self._class_token_log_probs = {}
        self._class_default_log_prob = {}
        for cat in self._classes:
            denom = class_total_weights[cat] + self.alpha * vocab_size
            self._class_default_log_prob[cat] = math.log(self.alpha / denom)
            self._class_token_log_probs[cat] = {
                tok: math.log((weight + self.alpha) / denom)
                for tok, weight in class_tfidf_weights[cat].items()
            }

        self._is_trained = True
        return {
            "sample_count": self._sample_count,
            "category_count": len(self._classes),
            "vocab_size": len(self._vocab),
        }

    def _match_rules(
        self,
        raw_description: str,
        normalized_merchant: str,
        rules: list[MerchantRule],
    ) -> Optional[MerchantRule]:
        enabled_rules = [r for r in rules if r.enabled and r.pattern.strip() and r.category_name.strip()]
        enabled_rules.sort(key=lambda r: (r.priority, r.rule_id or 0))

        raw_upper = (raw_description or "").upper()
        norm_upper = (normalized_merchant or "").upper()

        for rule in enabled_rules:
            pat = rule.pattern.strip()
            if rule.is_regex:
                try:
                    if re.search(pat, raw_description, flags=re.IGNORECASE) or re.search(
                        pat, normalized_merchant, flags=re.IGNORECASE
                    ):
                        return rule
                except re.error:
                    continue
            else:
                pat_upper = pat.upper()
                if pat_upper in raw_upper or pat_upper in norm_upper:
                    return rule
        return None

    def predict(
        self,
        raw_description: str,
        rules: Optional[list[MerchantRule]] = None,
    ) -> PredictionResult:
        """Predict category using Merchant Rules first, then local TF-IDF/Naive Bayes."""
        normalized = normalize_merchant_text(raw_description)

        if rules:
            matched_rule = self._match_rules(raw_description, normalized, rules)
            if matched_rule is not None:
                return PredictionResult(
                    category_name=matched_rule.category_name,
                    confidence=1.0,
                    source=ClassificationSource.RULE,
                    matched_rule_pattern=matched_rule.pattern,
                    top_candidates=[(matched_rule.category_name, 1.0)],
                )

        tokens = tokenize_description(normalized)
        if not self._is_trained or not tokens or not self._classes:
            return PredictionResult(
                category_name="Uncategorized",
                confidence=0.0,
                source=ClassificationSource.UNASSIGNED,
                top_candidates=[],
            )

        matched_tokens = [tok for tok in tokens if tok in self._vocab]
        if not matched_tokens:
            return PredictionResult(
                category_name="Uncategorized",
                confidence=0.0,
                source=ClassificationSource.UNASSIGNED,
                top_candidates=[],
            )

        tf_counts = Counter(matched_tokens)
        log_scores: dict[str, float] = {}
        for cat in self._classes:
            score = self._class_log_priors[cat]
            tok_probs = self._class_token_log_probs[cat]
            default_lp = self._class_default_log_prob[cat]
            for tok, count in tf_counts.items():
                tfidf_w = (1.0 + math.log(count)) * self._idf[tok]
                score += tfidf_w * tok_probs.get(tok, default_lp)
            log_scores[cat] = score

        # Numerically stable softmax
        max_log = max(log_scores.values())
        exp_scores = {cat: math.exp(val - max_log) for cat, val in log_scores.items()}
        total_exp = sum(exp_scores.values())
        probs = {cat: val / total_exp for cat, val in exp_scores.items()}

        ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        top_cat, top_prob = ranked[0]
        return PredictionResult(
            category_name=top_cat,
            confidence=round(float(top_prob), 4),
            source=ClassificationSource.ML,
            top_candidates=[(c, round(float(p), 4)) for c, p in ranked[:3]],
        )

    def train_from_db(self, db: LedgerDatabase) -> dict[str, int]:
        """Train model from explicit training_samples plus all reviewed transactions."""
        samples = list(db.list_training_samples())
        reviewed_txs = db.list_transactions(reviewed=True)
        for tx in reviewed_txs:
            if tx.category_name and tx.category_name != "Uncategorized":
                samples.append((tx.normalized_merchant or tx.raw_description, tx.category_name))
        return self.fit(samples)

    def reclassify_unreviewed(
        self,
        db: LedgerDatabase,
        review_threshold: float = 0.70,
    ) -> dict[str, int]:
        """Re-run rule + ML classification across all unreviewed transactions in SQLite."""
        rules = db.list_merchant_rules(enabled_only=True)
        unreviewed = db.list_transactions(reviewed=False)

        updated_count = 0
        auto_confident_count = 0
        needs_review_count = 0

        for tx in unreviewed:
            if tx.tx_id is None:
                continue
            pred = self.predict(tx.raw_description, rules=rules)
            db.update_transaction_category(
                tx_id=tx.tx_id,
                category_name=pred.category_name,
                confidence=pred.confidence,
                source=pred.source,
                reviewed=False,
            )
            updated_count += 1
            if pred.confidence >= review_threshold:
                auto_confident_count += 1
            else:
                needs_review_count += 1

        return {
            "updated_count": updated_count,
            "auto_confident_count": auto_confident_count,
            "needs_review_count": needs_review_count,
        }

    def get_model_stats(self) -> dict[str, Any]:
        """Return live local ML model metrics."""
        return {
            "is_trained": self._is_trained,
            "vocab_size": len(self._vocab),
            "category_count": len(self._classes),
            "sample_count": self._sample_count,
        }
