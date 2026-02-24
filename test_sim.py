import os
import json
import time

# Simulation logic: generate some "results"
print(">>> Starting Spiking Neural Network simulation...")
time.sleep(1)
print(">>> Computing latency and accuracy...")

results = {
    "accuracy": 0.895,
    "latency_ms": 12.4,
    "energy_joules": 0.05
}

# The target directory is provided via environment variable by grun.py
run_dir = os.getenv("EXPERIMENT_RUN_DIR", "./run_dir")
os.makedirs(run_dir, exist_ok=True)

with open(os.path.join(run_dir, "results.json"), "w") as f:
    json.dump(results, f, indent=4)

print(f">>> Simulation complete. Results saved to {run_dir}/results.json")
