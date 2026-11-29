import sys
from pathlib import Path

# El paquete `recommender` vive dentro de la carpeta de DAGs (así Airflow lo encuentra).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dags"))
