"""UTF-8 byte tokenizer; no external tokenizer service is needed."""

class ByteTokenizer:
    vocab_size = 258
    bos_id = 256
    eos_id = 257

    def encode(self, text: str, add_bos: bool = False, add_eos: bool = False) -> list[int]:
        ids = list(text.encode("utf-8"))
        if add_bos:
            ids.insert(0, self.bos_id)
        if add_eos:
            ids.append(self.eos_id)
        return ids

    def decode(self, ids: list[int]) -> str:
        data = bytes(int(token) for token in ids if 0 <= int(token) <= 255)
        return data.decode("utf-8", errors="replace")
