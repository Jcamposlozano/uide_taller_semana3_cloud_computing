"""Adaptación de PipeLine (1).ipynb. Una ejecución por vez en el entrenador."""
import csv
import io
import json
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

import joblib
from sklearn.base import clone
from sklearn.datasets import load_iris
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             roc_auc_score, average_precision_score)
from threadpoolctl import threadpool_limits
import storage
from sklearn.linear_model import LogisticRegression, RidgeClassifier, SGDClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import (
    RandomForestClassifier, GradientBoostingClassifier,
    AdaBoostClassifier, ExtraTreesClassifier
)

from sklearn.naive_bayes import GaussianNB
models = {
    "Logistic Regression": LogisticRegression(max_iter=1000),
    "Ridge Classifier": RidgeClassifier(),
    "SGD Classifier": SGDClassifier(loss="log_loss", max_iter=1000, random_state=42),
    "KNN": KNeighborsClassifier(n_neighbors=5),
    "SVM": SVC(probability=True, random_state=42),
    "Decision Tree": DecisionTreeClassifier(random_state=42),
    "Random Forest": RandomForestClassifier(random_state=42),
    "Extra Trees": ExtraTreesClassifier(random_state=42),
    "Gradient Boosting": GradientBoostingClassifier(random_state=42),
    "AdaBoost": AdaBoostClassifier(random_state=42),
    "Naive Bayes": GaussianNB()
}


def evaluate(pipe, x, y):
    pred = pipe.predict(x)
    score = (pipe.predict_proba(x)[:, 1] if hasattr(pipe, "predict_proba")
             else pipe.decision_function(x))
    return dict(accuracy=accuracy_score(y, pred), precision=precision_score(y, pred, zero_division=0),
                recall=recall_score(y, pred, zero_division=0), f1=f1_score(y, pred, zero_division=0),
                roc_auc=roc_auc_score(y, score), average_precision=average_precision_score(y, score))


def train():
    run = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    x, y = load_iris(return_X_y=True)
    x, y = x[y > 0], y[y > 0] - 1
    dev, test, yd, yt = train_test_split(x, y, test_size=.2, stratify=y, random_state=42)
    train_x, val, train_y, yv = train_test_split(dev, yd, test_size=.2, stratify=yd, random_state=42)
    rows = []

    def fit(name, estimator, tx, ty, vx, vy, stage):
        start = perf_counter()
        pipe = make_pipeline(StandardScaler(), clone(estimator)).fit(tx, ty)
        duration = round((perf_counter() - start) * 1000, 3)
        rows.append(dict(run=run, model=name, stage=stage, fit_ms=duration, n_train=len(ty),
                         n_eval=len(vy), train_score=pipe.score(tx, ty), **evaluate(pipe, vx, vy)))
        buf = io.BytesIO()
        joblib.dump(pipe, buf, compress=3)
        storage.put(f"runs/{run}/{name}.joblib", buf.getvalue())

    with threadpool_limits(limits=1):
        for name, estimator in models.items():
            fit(name, estimator, train_x, train_y, val, yv, "validation")
        rows.sort(key=lambda row: (-row["f1"], -row["roc_auc"], row["model"]))
        winner = rows[0]["model"]
        fit("Final - " + winner, models[winner], dev, yd, test, yt, "test")

    report = io.StringIO()
    writer = csv.DictWriter(report, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    storage.put(f"runs/{run}/metrics.csv", report.getvalue().encode())
    result = dict(run=run, winner=winner, rows=rows)
    # La interfaz descubre la corrida solo después de guardar todos los objetos.
    storage.put(f"published/{run}.json", json.dumps(result).encode())
    return result


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
