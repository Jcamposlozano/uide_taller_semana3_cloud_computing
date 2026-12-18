"""Validaciones locales sin credenciales ni llamadas a AWS."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent
template = json.loads((ROOT/"iris.json").read_text())
resources = template["Resources"]
config = resources["Distribution"]["Properties"]["DistributionConfig"]


class Architecture(unittest.TestCase):
    """Valida relaciones entre servicios sin desplegar ni usar credenciales de AWS."""
    def test_generator(self):
        """Compara la plantilla guardada con el generador y comprueba la sintaxis Bash."""
        self.assertEqual(template, json.loads(subprocess.check_output([sys.executable, ROOT/"template.py"])))
        for script in ROOT.glob("*.sh"):
            subprocess.run(["bash", "-n", script], check=True)

    def test_docker(self):
        """Comprueba el arranque de Compose, el acceso a IMDSv2 y los parámetros de cada EC2."""
        for role in ("Train", "Predict"):
            launch = resources[role+"Launch"]["Properties"]["LaunchTemplateData"]
            self.assertEqual(launch["MetadataOptions"]["HttpPutResponseHopLimit"], 2)
            script = launch["UserData"]["Fn::Base64"]["Fn::Sub"]
            subprocess.run(["bash", "-n"], input=script, text=True, check=True)
            self.assertIn("/"+role+".zip", script)
            self.assertIn("docker load", script)
            self.assertIn("docker compose -f docker-compose.yml up --no-build", script)
            self.assertIn("IRIS_PORT=8000", script)
            self.assertIn("IRIS_BUCKET=${Bucket}", script)

    def test_frontend(self):
        """Verifica que el sitio se sirve por S3 privado y solo los backends tienen grupos de destino."""
        self.assertEqual(config["DefaultCacheBehavior"]["TargetOriginId"], "web")
        self.assertEqual(config["DefaultRootObject"], "index.html")
        self.assertTrue(all(resources["Site"]["Properties"]["PublicAccessBlockConfiguration"].values()))
        self.assertEqual(config["Origins"][0]["OriginAccessControlId"], {"Ref":"SiteAccess"})
        self.assertIn("AWS:SourceArn", json.dumps(resources["SitePolicy"]))
        self.assertEqual(resources["ALB"]["Properties"]["Scheme"], "internal")
        self.assertEqual({k for k,v in resources.items() if v["Type"].endswith("::TargetGroup")},
                         {"TrainTarget","PredictTarget"})
        self.assertIn("VpcOriginConfig", config["Origins"][1])

    def test_routes(self):
        """Contrasta las rutas del proxy local, los comportamientos de CloudFront y las reglas del ALB."""
        proxy = json.loads((ROOT.parents[1]/"01-frontend/proxy.conf.json").read_text())
        paths = {k.replace("**","*") for k in proxy}
        behaviors = config["CacheBehaviors"]
        self.assertEqual({b["PathPattern"] for b in behaviors}, paths)
        for b in behaviors:
            path = b["PathPattern"]
            route = "TrainRoute" if path == "/train" else "PredictRoute"
            self.assertIn(path, resources[route]["Properties"]["Conditions"][0]["Values"])
            self.assertEqual(b["TargetOriginId"], "api")
            self.assertEqual(b["CachePolicyId"],"4135ea2d-6df8-44a3-9df3-4b5a84be39ad")
            self.assertEqual("POST" in b["AllowedMethods"],path in ["/train","/predict"])

    def test_access(self):
        """Prueba la función de acceso con dos IP simuladas y verifica su asociación a todas las rutas."""
        code = resources["ClassroomAccess"]["Properties"]["FunctionCode"]["Fn::Sub"]
        js = code.replace("${Classroom}", "203.0.113.10/32") + """
const req = {uri: '/train'};
if(handler({viewer:{ip:'203.0.113.10'},request:req}) !== req) process.exit(1);
if(handler({viewer:{ip:'203.0.113.11'},request:req}).statusCode !== 403) process.exit(1);
"""
        subprocess.run(["node","-e",js],check=True)
        for b in config["CacheBehaviors"]+[config["DefaultCacheBehavior"]]:
            self.assertEqual(b["ViewerProtocolPolicy"],"redirect-to-https")
            self.assertEqual(b["FunctionAssociations"][0]["EventType"],"viewer-request")


if __name__ == "__main__":
    unittest.main()
