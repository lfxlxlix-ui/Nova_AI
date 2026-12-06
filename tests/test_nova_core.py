"""Fast CPU smoke tests for the independent NOVA Core."""
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

import torch

from nova_core.model import NOVACore
from nova_core.tokenizer import ByteTokenizer
from nova_core.train import estimate_loss, load_corpus, save_checkpoint


class TokenizerTests(unittest.TestCase):
    def test_round_trip_multilingual_text(self):
        tokenizer = ByteTokenizer()
        text = "Привет, NOVA! hello мир translit privet"
        self.assertEqual(tokenizer.decode(tokenizer.encode(text)), text)

    def test_special_tokens_are_not_decoded_as_text(self):
        tokenizer = ByteTokenizer()
        ids = tokenizer.encode("тест", add_bos=True, add_eos=True)
        self.assertEqual(ids[0], tokenizer.bos_id)
        self.assertEqual(ids[-1], tokenizer.eos_id)
        self.assertEqual(tokenizer.decode(ids), "тест")


class TrainingUtilityTests(unittest.TestCase):
    def test_load_corpus_reads_utf8_text(self):
        tokenizer = ByteTokenizer()
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "sample.txt").write_text("Привет NOVA " * 20, encoding="utf-8")
            tokens = load_corpus(Path(folder), tokenizer)
        self.assertGreater(len(tokens), 100)
        self.assertEqual(tokens.dtype, torch.long)

    def test_validation_loss_is_finite(self):
        model = NOVACore(width=32, layers=1, heads=4, context_length=16, dropout=0.0)
        source = torch.randint(0, 258, (128,))
        loss = estimate_loss(model, source, context=16, batch_size=2, device=torch.device("cpu"), batches=2)
        self.assertTrue(torch.isfinite(torch.tensor(loss)).item())

    def test_checkpoint_round_trip(self):
        model = NOVACore(width=32, layers=1, heads=4, context_length=16)
        optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
        args = SimpleNamespace(steps=1, width=32)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "test.pt")
            save_checkpoint(path, model, optimizer, 1, args, 4.2)
            state = torch.load(path, map_location="cpu", weights_only=False)
        self.assertEqual(state["training_steps"], 1)
        self.assertEqual(state["config"]["width"], 32)
        self.assertIn("optimizer_state", state)


class ModelTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(7)
        self.model = NOVACore(width=32, layers=2, heads=4, context_length=32, dropout=0.0)

    def test_forward_and_loss(self):
        tokens = torch.randint(0, 258, (2, 16))
        targets = torch.randint(0, 258, (2, 16))
        logits, loss = self.model(tokens, targets)
        self.assertEqual(tuple(logits.shape), (2, 16, 258))
        self.assertTrue(torch.isfinite(loss).item())

    def test_generation_preserves_prompt_and_adds_tokens(self):
        self.model.eval()
        prompt = torch.tensor([[256, 80, 81]], dtype=torch.long)
        result = self.model.generate(prompt, max_new_tokens=4, temperature=1.0, top_k=10)
        self.assertEqual(tuple(result.shape), (1, 7))
        self.assertTrue(torch.equal(result[:, :3], prompt))

    def test_rejects_context_longer_than_config(self):
        tokens = torch.randint(0, 258, (1, 33))
        with self.assertRaises(ValueError):
            self.model(tokens)


if __name__ == "__main__":
    unittest.main()
