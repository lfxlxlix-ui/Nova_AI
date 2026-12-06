"""Fast CPU smoke tests for the independent NOVA Core."""
import unittest

import torch

from nova_core.model import NOVACore
from nova_core.tokenizer import ByteTokenizer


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
