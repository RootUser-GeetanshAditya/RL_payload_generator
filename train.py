# train.py
import os
import json
import pickle
import shutil
from datetime import datetime

import config
from utils.sandbox import analyze_payload
from utils.generator import generate_payload
from agents.q_agent import QLearningAgent


class EvasionTrainer:
    def __init__(self):
        self.agent      = QLearningAgent(epsilon=1.0)
        self.best_score = float("inf")
        self.best_config: tuple | None = None
        self.history: list[dict] = []

    # ── state encoding ────────────────────────────────────────────────────────

    def _state_to_index(self, loader: str, cert: str, xor_key: int) -> int:
        try:
            loader_i = config.LOADERS.index(loader)
            cert_i   = config.CERTIFICATES.index(cert)
            xor_i    = config.XOR_KEYS.index(xor_key)
        except ValueError:
            return 0
        n_keys = len(config.XOR_KEYS)
        n_certs = len(config.CERTIFICATES)
        return loader_i * (n_certs * n_keys) + cert_i * n_keys + xor_i

    # ── training loop ─────────────────────────────────────────────────────────

    def train(self, episodes: int | None = None) -> dict:
        episodes = episodes or config.EPISODES
        print(f"[+] Starting training for {episodes} episodes")

        for ep in range(episodes):
            loader, cert, xor_key = self.agent.choose_action(None)
            state = self._state_to_index(loader, cert, xor_key)

            try:
                exe_path = generate_payload(loader, cert, xor_key)
                if not os.path.exists(exe_path):
                    raise RuntimeError("Payload generation failed")
                score  = analyze_payload(exe_path)
                reward = max(0, 100 - score)
            except Exception as exc:
                print(f"[!] Episode {ep} failed: {exc}")
                score  = 100
                reward = 0

            self.agent.update(state, reward)

            if score < self.best_score:
                self.best_score  = score
                self.best_config = (loader, cert, xor_key)
                print(f"[!] NEW BEST: {score}% (loader={loader}, cert={cert}, key={xor_key})")
                self.history.append({
                    "episode": ep,
                    "loader":  loader,
                    "cert":    cert,
                    "xor_key": xor_key,
                    "score":   score,
                })

            if ep % 10 == 0 or ep == episodes - 1:
                print(f"Ep {ep}: Score={score}% | Epsilon={self.agent.epsilon:.3f}")
                self._save_checkpoint(ep)

        print(f"\n[+] Training complete — Best score: {self.best_score}%")
        final_path = self._generate_final_payload()
        self._save_final_model()

        return {
            "best_score":  self.best_score,
            "best_config": list(self.best_config) if self.best_config else None,
            "final_payload": final_path,
            "history":     self.history,
        }

    # ── final payload ─────────────────────────────────────────────────────────

    def _generate_final_payload(self) -> str:
        if not self.best_config:
            raise RuntimeError("No best configuration found after training")

        loader, cert, xor_key = self.best_config
        print("[+] Generating final best payload...")
        path = generate_payload(loader, cert, xor_key)

        final_name = f"best_payload_{self.best_score:.0f}pct.exe"
        final_path = os.path.join(config.BEST_PAYLOADS_DIR, final_name)
        shutil.move(path, final_path)
        print(f"[+] Saved: {final_path}")
        return final_path

    # ── persistence ───────────────────────────────────────────────────────────

    def _save_checkpoint(self, episode: int) -> None:
        checkpoint = {
            "q_table":     self.agent.q_table,
            "epsilon":     self.agent.epsilon,
            "best_score":  self.best_score,
            "best_config": self.best_config,
            "episode":     episode,
            "timestamp":   datetime.now().isoformat(),
        }
        path = os.path.join(config.MODELS_DIR, f"checkpoint_ep{episode}.pkl")
        _atomic_pickle(checkpoint, path)
        print(f"[+] Checkpoint saved: {path}")

    def _save_final_model(self) -> None:
        model = {
            "q_table":     self.agent.q_table,
            "epsilon":     self.agent.epsilon,
            "best_score":  self.best_score,
            "best_config": self.best_config,
            "history":     self.history,
            "config": {
                "loaders": config.LOADERS,
                "certs":   config.CERTIFICATES,
                "xor_keys": config.XOR_KEYS,
            },
        }
        model_path = os.path.join(config.MODELS_DIR, "final_agent.pkl")
        _atomic_pickle(model, model_path)

        hist_path = os.path.join(config.HISTORY_DIR, "training_history.json")
        with open(hist_path, "w") as f:
            json.dump(self.history, f, indent=2)

        print(f"[+] Final model saved: {model_path}")
        print(f"[+] Training history saved: {hist_path}")

    @classmethod
    def load(cls, model_path: str | None = None) -> "EvasionTrainer":
        """Restore a trainer from a saved model."""
        path = model_path or os.path.join(config.MODELS_DIR, "final_agent.pkl")
        with open(path, "rb") as f:
            data = pickle.load(f)

        trainer = cls.__new__(cls)
        trainer.agent             = QLearningAgent()
        trainer.agent.q_table     = data["q_table"]
        trainer.agent.epsilon     = data["epsilon"]
        trainer.best_score        = data.get("best_score", 100)
        trainer.best_config       = data.get("best_config")
        trainer.history           = data.get("history", [])
        return trainer


# ── helpers ───────────────────────────────────────────────────────────────────

def _atomic_pickle(obj, path: str) -> None:
    with open(path, "wb") as f:
        pickle.dump(obj, f)
        f.flush()
        os.fsync(f.fileno())


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    trainer = EvasionTrainer()
    result  = trainer.train()
    print(f"\n[+] Done. Best: {result['best_score']}% → {result['final_payload']}")
