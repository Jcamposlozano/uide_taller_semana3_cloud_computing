"""Prueba autocontenida de lectura. La prueba integral usa los modelos del taller."""
import io
import json
import unittest
from unittest.mock import patch
import joblib
from fastapi.testclient import TestClient
from moto import mock_aws
from sklearn.dummy import DummyClassifier
import app
import storage


class PredictionTest(unittest.TestCase):
    """Comprueba el contrato de la API con un bucket en memoria de Moto."""
    @mock_aws
    @patch.object(storage, "BUCKET", "iris-test")
    def test_read(self):
        """Prueba el catálogo vacío, una predicción determinista y dos entradas inválidas."""
        # Descartar cualquier cliente previo antes de solicitar el cliente interceptado por Moto.
        storage.s3.cache_clear()
        s3 = storage.s3()
        s3.create_bucket(Bucket=storage.BUCKET)
        api = TestClient(app.app)
        self.assertEqual(api.post("/train").status_code, 404)
        sample = dict(sepal_length=5.9, sepal_width=3, petal_length=4.2, petal_width=1.5)
        self.assertEqual(api.post("/predict", json=sample).status_code, 409)
        run = "20260101T000000Z-0123456789"
        name = "Final - Demo"
        data = io.BytesIO()
        joblib.dump(DummyClassifier(strategy="constant", constant=1).fit([[1]*4,[2]*4],[0,1]), data)
        s3.put_object(Bucket=storage.BUCKET, Key=f"runs/{run}/{name}.joblib", Body=data.getvalue())
        s3.put_object(Bucket=storage.BUCKET, Key=f"published/{run}.json",
                      Body=json.dumps(dict(winner="Demo",rows=[dict(model=name)])).encode())
        self.assertEqual(api.post("/predict", json=sample).json()["class_name"], "virginica")
        self.assertEqual(api.post("/predict", json=dict(sample, model="../bad")).status_code, 404)
        self.assertEqual(api.post("/predict", json=dict(sample, petal_length=-1)).status_code, 422)
