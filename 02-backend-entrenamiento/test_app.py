"""Verifica la publicación completa en un bucket simulado y la exclusión mutua."""
import csv
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from moto import mock_aws
import app
import storage


class TrainingTest(unittest.TestCase):
    """Comprueba el contrato de la API con un bucket en memoria de Moto."""
    @mock_aws
    @patch.object(storage, "BUCKET", "iris-test")
    def test_publish(self):
        """Simula un entrenamiento ocupado y verifica 11 candidatos, el ganador y el CSV."""
        # Descartar cualquier cliente previo antes de solicitar el cliente interceptado por Moto.
        storage.s3.cache_clear()
        s3 = storage.s3()
        s3.create_bucket(Bucket=storage.BUCKET)
        api = TestClient(app.app)
        self.assertEqual(api.post("/predict").status_code, 404)
        with app.busy:
            self.assertEqual(api.post("/train").status_code, 409)
        response = api.post("/train")
        self.assertEqual(response.status_code, 201)
        run = response.json()["run"]
        keys = [o["Key"] for o in s3.list_objects_v2(Bucket=storage.BUCKET)["Contents"]]
        self.assertIn(f"published/{run}.json", keys)
        self.assertEqual(sum(k.endswith(".joblib") for k in keys), 12)
        csv_data = s3.get_object(Bucket=storage.BUCKET, Key=f"runs/{run}/metrics.csv")["Body"].read()
        rows = list(csv.DictReader(csv_data.decode().splitlines()))
        self.assertEqual([r["stage"] for r in rows], ["validation"]*11 + ["test"])
        self.assertEqual(rows[-1]["model"], "Final - " + rows[0]["model"])
