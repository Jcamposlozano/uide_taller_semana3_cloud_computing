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

# Estos nombres también aparecen en el CSV, el selector de Angular y las claves de S3.
# Las instancias se usan como plantillas. clone() evita reutilizar parámetros aprendidos.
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
    """Calcula seis métricas de clasificación binaria sobre un conjunto reservado.

    pipe es el pipeline ya ajustado. x contiene cuatro medidas por flor e y contiene
    las etiquetas reales. La clase positiva es virginica (1). Las métricas de umbral
    usan etiquetas. ROC AUC y precisión promedio usan la puntuación continua para
    ordenar las muestras. Si un cociente queda indefinido, se informa cero.
    """
    pred = pipe.predict(x)
    # RidgeClassifier ofrece distancia a la frontera de decisión en lugar de probabilidades.
    score = (pipe.predict_proba(x)[:, 1] if hasattr(pipe, "predict_proba")
             else pipe.decision_function(x))
    return dict(accuracy=accuracy_score(y, pred), precision=precision_score(y, pred, zero_division=0),
                recall=recall_score(y, pred, zero_division=0), f1=f1_score(y, pred, zero_division=0),
                roc_auc=roc_auc_score(y, score), average_precision=average_precision_score(y, score))


def train():
    """Crea una versión completa de Iris y devuelve su manifiesto.

    El resultado incluye run, winner y rows. Cada fila identifica su etapa y el
    modelo serializado. Los objetos de una ejecución incompleta pueden quedar en
    runs/, pero el catálogo solo muestra versiones con manifiesto en published/.
    """
    # 1. La fecha UTC permite ordenar versiones y el sufijo distingue ejecuciones del mismo segundo.
    run = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    x, y = load_iris(return_X_y=True)
    # Iris codifica setosa, versicolor y virginica como 0, 1 y 2. Excluimos setosa
    # y convertimos las otras etiquetas en 0 y 1, como espera la API de predicción.
    x, y = x[y > 0], y[y > 0] - 1

    # 2. Reservar 20 de las 100 flores para la prueba final. Las 80 restantes se
    # dividen en 64 de ajuste y 16 de validación, conservando la proporción de clases.
    dev, test, yd, yt = train_test_split(x, y, test_size=.2, stratify=y, random_state=42)
    train_x, val, train_y, yv = train_test_split(dev, yd, test_size=.2, stratify=yd, random_state=42)
    rows = []

    def fit(name, estimator, tx, ty, vx, vy, stage):
        """Ajusta una copia de estimator y guarda el pipeline bajo el nombre name.

        tx y ty son las entradas y etiquetas de ajuste. vx y vy corresponden a la
        etapa indicada por stage. Añade una fila a rows y escribe el modelo con su
        escalador para reutilizar exactamente la misma transformación en inferencia.
        """
        start = perf_counter()
        # El escalador aprende solo de tx. Usar las flores de evaluación filtraría información.
        pipe = make_pipeline(StandardScaler(), clone(estimator)).fit(tx, ty)
        # fit_ms incluye la creación y el ajuste. Excluye predicción, serialización y red.
        duration = round((perf_counter() - start) * 1000, 3)
        rows.append(dict(run=run, model=name, stage=stage, fit_ms=duration, n_train=len(ty),
                         n_eval=len(vy), train_score=pipe.score(tx, ty), **evaluate(pipe, vx, vy)))
        # BytesIO permite usar el mismo almacenamiento para un archivo local o un objeto S3.
        buf = io.BytesIO()
        joblib.dump(pipe, buf, compress=3)
        storage.put(f"runs/{run}/{name}.joblib", buf.getvalue())

    # 3. El bucle procesa un estimador a la vez. El límite controla los hilos de
    # bibliotecas numéricas compatibles, independientemente de los workers de Uvicorn.
    with threadpool_limits(limits=1):
        for name, estimator in models.items():
            fit(name, estimator, train_x, train_y, val, yv, "validation")
        # 4. Mayor F1, luego mayor ROC AUC y finalmente nombre en orden alfabético.
        rows.sort(key=lambda row: (-row["f1"], -row["roc_auc"], row["model"]))
        winner = rows[0]["model"]
        # Volver a ajustar con 80 datos. Solo esta copia se evalúa en las 20 flores de prueba.
        fit("Final - " + winner, models[winner], dev, yd, test, yt, "test")

    # 5. El CSV contiene once filas de validación y una de prueba. No mezclar ambas
    # etapas al ordenar los modelos porque se evaluaron con muestras distintas.
    report = io.StringIO()
    writer = csv.DictWriter(report, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    storage.put(f"runs/{run}/metrics.csv", report.getvalue().encode())
    result = dict(run=run, winner=winner, rows=rows)
    # La interfaz descubre la corrida solo después de guardar todos los objetos.
    storage.put(f"published/{run}.json", json.dumps(result).encode())
    return result



# Al invocar el archivo directamente se omite el bloqueo HTTP. Usar con la API detenida.
if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
