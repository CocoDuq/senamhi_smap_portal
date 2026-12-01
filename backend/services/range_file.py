"""Archivo de solo lectura respaldado por rangos HTTP autenticados."""
import io
import re
from functools import lru_cache


class RangeFile(io.RawIOBase):
    block_size = 256 * 1024

    def __init__(self, session, url):
        super().__init__()
        self.session, self.url, self.offset = session, url, 0
        self.size = None
        self.block = lru_cache(maxsize=16)(self.fetch_block)
        self.block(0)

    def fetch_block(self, index):
        start = index * self.block_size
        stop = start + self.block_size - 1
        with self.session.get(self.url, headers={'Range': f'bytes={start}-{stop}', 'Accept-Encoding': 'identity'},
                              stream=True, timeout=(10, 40)) as response:
            response.raise_for_status()
            bounds = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
            if response.status_code != 206 or not bounds:
                raise OSError('El servidor no admite rangos HTTP para este archivo')
            first, last, total = map(int, bounds.groups())
            if first != start or last != min(stop, total - 1) or (self.size is not None and self.size != total):
                raise OSError('El servidor respondió con un rango HTTP inesperado')
            length = last - first + 1
            data = response.raw.read(length + 1)
            if len(data) != length:
                raise OSError('El servidor devolvió un bloque HTTP incompleto')
            self.size = total
            return data

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.offset

    def seek(self, offset, whence=io.SEEK_SET):
        origin = {io.SEEK_SET: 0, io.SEEK_CUR: self.offset, io.SEEK_END: self.size}[whence]
        position = origin + offset
        if position < 0:
            raise ValueError('Posición negativa')
        self.offset = position
        return self.offset

    def readinto(self, buffer):
        destination = memoryview(buffer).cast('B')
        length = min(len(destination), max(0, self.size - self.offset))
        copied = 0
        while copied < length:
            index, position = divmod(self.offset, self.block_size)
            chunk = self.block(index)
            count = min(length - copied, len(chunk) - position)
            destination[copied:copied + count] = chunk[position:position + count]
            self.offset += count
            copied += count
        return copied

    def close(self):
        self.block.cache_clear()
        super().close()
