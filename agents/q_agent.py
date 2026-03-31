# agents/q_agent.py
import random
import config


class QLearningAgent:
    def __init__(
        self,
        learning_rate: float = config.LEARNING_RATE,
        discount:      float = 0.9,
        epsilon:       float = 1.0,
        epsilon_min:   float = 0.01,
        epsilon_decay: float = 0.995,
    ):
        self.q_table:      dict[int, float] = {}
        self.alpha         = learning_rate
        self.gamma         = discount
        self.epsilon       = epsilon
        self.epsilon_min   = epsilon_min
        self.epsilon_decay = epsilon_decay

    # ── value helpers ─────────────────────────────────────────────────────────

    def get_state_value(self, state: int) -> float:
        return self.q_table.get(state, 0.0)

    # ── action selection ──────────────────────────────────────────────────────

    def choose_action(self, state) -> tuple:
        """Epsilon-greedy: returns (loader, cert, xor_key)."""
        if random.random() < self.epsilon or not self.q_table:
            return (
                random.choice(config.LOADERS),
                random.choice(config.CERTIFICATES),
                random.choice(config.XOR_KEYS),
            )
        best_state = max(self.q_table, key=lambda s: self.q_table[s])
        return self._state_to_action(best_state)

    def get_best_action(self) -> tuple:
        """Return the greedy best action without exploration."""
        if not self.q_table:
            return (
                random.choice(config.LOADERS),
                random.choice(config.CERTIFICATES),
                random.choice(config.XOR_KEYS),
            )
        best_state = max(self.q_table, key=lambda s: self.q_table[s])
        return self._state_to_action(best_state)

    # ── learning update ───────────────────────────────────────────────────────

    def update(self, state: int, reward: float) -> None:
        old = self.get_state_value(state)
        self.q_table[state] = old + self.alpha * (reward - old)
        if self.epsilon > self.epsilon_min:
            self.epsilon *= self.epsilon_decay

    # ── state ↔ action codec ──────────────────────────────────────────────────

    def _state_to_action(self, state_idx: int) -> tuple:
        n_certs = len(config.CERTIFICATES)
        n_keys  = len(config.XOR_KEYS)
        loader_i = state_idx // (n_certs * n_keys)
        cert_i   = (state_idx // n_keys) % n_certs
        xor_i    = state_idx % n_keys
        return (
            config.LOADERS[loader_i],
            config.CERTIFICATES[cert_i],
            config.XOR_KEYS[xor_i],
        )
