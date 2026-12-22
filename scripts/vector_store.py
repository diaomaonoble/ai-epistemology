#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Optional Ollama vector storage; Markdown retrieval never depends on availability."""
from __future__ import annotations
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import warnings
from store_io import atomic_write, file_lock

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    np = None
    HAS_NUMPY = False
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    requests = None
    HAS_REQUESTS = False
import urllib.request

# No directory creation on import or queries.
SKILL_DIR = Path(os.environ.get('WORKSPACE_ROOT') or Path(__file__).resolve().parent.parent).expanduser().resolve()
VECTOR_DIR = SKILL_DIR / 'memory' / 'vectors'
VEC_INDEX_FILE = VECTOR_DIR / 'index.json'
VEC_NPY_FILE = VECTOR_DIR / 'vectors.npy'
OLLAMA_URL = 'http://localhost:11434/api/embed'
EMBED_MODEL = 'qwen3-embedding:8b'
EMBED_TIMEOUT = (0.5, 5.0)  # 读超时须覆盖CUDA runner冷唤醒(实测~3.1s)；模型完全未加载会超时降级，下一次即热
EMBED_DIM = None
EMBED_FALLBACK = False  # compatibility flag: never fabricate zero vectors


def _ensure_ollama_running():
    """Compatibility no-op: do not manage a shared service from search."""
    return False


def _release_ollama_model():
    """Compatibility no-op: do not stop a shared model from search."""
    return None


def _warn(operation, error):
    warnings.warn(f'[vector_store] {operation} unavailable: {error}', RuntimeWarning, stacklevel=2)


def _require_numpy():
    if not HAS_NUMPY:
        raise RuntimeError('numpy is not available; vector operations disabled')


def _validate_vector(value, dimension=None):
    _require_numpy()
    with np.errstate(over='ignore', invalid='ignore'):
        vector = np.asarray(value, dtype=np.float32)
    if vector.ndim != 1 or vector.size == 0:
        raise ValueError('embedding must be a nonempty one-dimensional vector')
    if not np.isfinite(vector).all() or not np.any(vector != 0):
        raise ValueError('embedding contains nonfinite values or is a zero vector')
    if dimension is not None and vector.size != dimension:
        raise ValueError(f'embedding dimension mismatch: {vector.size} vs {dimension}')
    return vector


def _infer_embed_dim() -> int:
    _, vectors = _load_store()
    return int(vectors.shape[1]) if vectors.shape[0] else 0


def _post_json_urllib(url, payload, timeout):
    """Stdlib POST that ignores env proxies, so localhost never goes through Clash."""
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(
        url, data=data, headers={'Content-Type': 'application/json'}, method='POST')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def get_embedding(text: str, model: str = EMBED_MODEL) -> np.ndarray:
    """One bounded request, no service startup or fabricated success on failure."""
    global EMBED_DIM
    _require_numpy()
    if not isinstance(text, str) or not text.strip():
        raise ValueError('embedding input must be nonempty text')
    payload = {'model': model, 'input': text, 'keep_alive': '2m'}
    if HAS_REQUESTS:
        response = requests.post(OLLAMA_URL,
            json=payload,
            timeout=EMBED_TIMEOUT, proxies={'http': '', 'https': ''}, allow_redirects=False)
        response.raise_for_status()
        result = response.json()
    else:
        # Stdlib fallback: first try the normal read timeout, then allow one
        # longer attempt so a cold 4.7GB model load does not silently degrade.
        try:
            result = _post_json_urllib(OLLAMA_URL, payload, EMBED_TIMEOUT[1])
        except (TimeoutError, OSError):
            result = _post_json_urllib(OLLAMA_URL, payload, 30.0)
    if not isinstance(result, dict):
        raise ValueError('invalid embedding response')
    if 'embeddings' in result:
        batch = result['embeddings']
        if not isinstance(batch, list) or len(batch) != 1:
            raise ValueError('embedding response must contain exactly one vector')
        value = batch[0]
    else:
        value = result.get('embedding', [])
    vector = _validate_vector(value)
    EMBED_DIM = int(vector.size)
    return vector


def _validate_store(index, vectors, raw_vectors=None):
    if not isinstance(index, dict):
        raise ValueError('vector index must be an object')
    if vectors.ndim != 2 or vectors.dtype.kind not in 'fiu':
        raise ValueError('vectors.npy must be a numeric two-dimensional matrix')
    count = int(vectors.shape[0])
    if count != len(index) or (count and vectors.shape[1] == 0):
        raise ValueError('vector/index row count or dimension mismatch')
    if not np.isfinite(vectors).all() or (count and not np.any(vectors != 0, axis=1).all()):
        raise ValueError('stored vectors contain nonfinite or zero rows')
    positions, digests = [], []
    for key, meta in index.items():
        if not isinstance(key, str) or not isinstance(meta, dict):
            raise ValueError('invalid vector index metadata')
        position = meta.get('_idx')
        if type(position) is not int:
            raise ValueError('vector index _idx must be an integer')
        positions.append(position)
        digests.append(meta.get('_vectors_sha256'))
    if sorted(positions) != list(range(count)):
        raise ValueError('vector index positions must be unique and contiguous')
    # Detect a crash/interleaving between the two atomic replacements, including
    # same-shape updates. Legacy files are accepted without query-time migration.
    if any(item is not None for item in digests):
        digest = hashlib.sha256(raw_vectors).hexdigest() if raw_vectors is not None else None
        if digest is None or any(item != digest for item in digests):
            raise ValueError('vector/index generation mismatch (incomplete write)')


def _load_store(_locked=False):
    """Read each index/matrix pair under the same lock used by writers.

    Empty stores stay read-only. A busy writer degrades quickly instead of
    blocking Markdown retrieval; digest validation still detects crash residue.
    """
    _require_numpy()
    if not _locked:
        if not VEC_INDEX_FILE.exists() and not VEC_NPY_FILE.exists():
            return {}, np.empty((0, 0), dtype=np.float32)
        with file_lock(VEC_INDEX_FILE, timeout=0.25):
            return _load_store(_locked=True)
    error = None
    for _ in range(3):
        try:
            a, b = VEC_INDEX_FILE.exists(), VEC_NPY_FILE.exists()
            if not a and not b:
                return {}, np.empty((0, 0), dtype=np.float32)
            if a != b:
                raise ValueError('incomplete vector store: index.json or vectors.npy is missing')
            index_bytes, vector_bytes = VEC_INDEX_FILE.read_bytes(), VEC_NPY_FILE.read_bytes()
            if index_bytes != VEC_INDEX_FILE.read_bytes() or vector_bytes != VEC_NPY_FILE.read_bytes():
                raise ValueError('vector store changed during read')
            index = json.loads(index_bytes.decode('utf-8'))
            vectors = np.load(io.BytesIO(vector_bytes), allow_pickle=False)
            _validate_store(index, vectors, vector_bytes)
            return index, vectors
        except (OSError, ValueError, TypeError, KeyError) as exc:
            error = exc
    raise ValueError(f'cannot load vector store: {error}') from error


def _load_index() -> dict:
    return _load_store()[0]


def _load_vectors() -> np.ndarray:
    return _load_store()[1]


def _save_index(index: dict):
    atomic_write(VEC_INDEX_FILE, json.dumps(index, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8'))


def _vector_bytes(vectors):
    stream = io.BytesIO()
    np.save(stream, vectors.astype(np.float32), allow_pickle=False)
    return stream.getvalue()


def _save_vectors(vectors: np.ndarray):
    atomic_write(VEC_NPY_FILE, _vector_bytes(vectors))


def _save_store(index, vectors):
    """Caller holds the RMW lock; roll back ordinary second-file I/O failures."""
    payload = _vector_bytes(vectors)
    digest = hashlib.sha256(payload).hexdigest()
    for meta in index.values():
        meta['_vectors_sha256'] = digest
    _validate_store(index, vectors, payload)
    json.dumps(index, ensure_ascii=False, allow_nan=False)
    previous = {p: p.read_bytes() if p.exists() else None for p in (VEC_NPY_FILE, VEC_INDEX_FILE)}
    try:
        _save_vectors(vectors)
        _save_index(index)
    except Exception:
        for path, original in previous.items():
            current = path.read_bytes() if path.exists() else None
            if current != original:
                if original is None:
                    path.unlink(missing_ok=True)
                else:
                    atomic_write(path, original)
        raise


def _source_path(category, exp_type, file_path=None):
    if file_path:
        path = Path(file_path).expanduser()
        return str((path if path.is_absolute() else SKILL_DIR / path).resolve())
    parent = SKILL_DIR / 'memory' / category
    if not parent.exists() and category and (SKILL_DIR / 'memory').is_dir():
        matches = [p for p in (SKILL_DIR / 'memory').iterdir()
                   if p.is_dir() and p.name.startswith(category + '-')]
        if len(matches) == 1:
            parent = matches[0]
    return str((parent / f'{exp_type or "感性"}.md').resolve())


def add_experience(exp_id: str, text: str, category: str, exp_type: str,
                   timestamp: str = None, file_path: str = None):
    """Add/update a source-scoped experience. Failure returns -1 without fake data."""
    try:
        vector = _validate_vector(get_embedding(text))
        source = _source_path(category, exp_type, file_path)
        # Generate before locking, then reload the latest store INSIDE the lock.
        with file_lock(VEC_INDEX_FILE):
            index, vectors = _load_store(_locked=True)
            if vectors.shape[0]:
                _validate_vector(vector, vectors.shape[1])
            key = next((k for k, meta in index.items()
                        if meta.get('exp_id', k) == exp_id and meta.get('category', '') == category
                        and _source_path(category, meta.get('type', ''), meta.get('file_path')) == source), None)
            if key is None:
                key = exp_id if exp_id not in index else json.dumps([category, source, exp_id], ensure_ascii=False)
                position = int(vectors.shape[0])
                vectors = np.vstack([vectors, vector]) if position else vector.reshape(1, -1)
            else:
                position = index[key]['_idx']
                vectors[position] = vector
            index[key] = dict(index.get(key, {}), category=category, type=exp_type,
                              exp_id=exp_id, _idx=position, ts=timestamp or '', file_path=source)
            index[key].pop('_deleted', None)
            _save_store(index, vectors)
        return position
    except Exception as exc:
        _warn('add_experience', exc)
        return -1


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a, b = _validate_vector(a).astype(np.float64), _validate_vector(b).astype(np.float64)
    if a.shape != b.shape:
        raise ValueError('cosine vectors have different dimensions')
    return float(np.clip(np.dot(a / np.linalg.norm(a), b / np.linalg.norm(b)), -1., 1.))


def semantic_search(query: str, top_k: int = 5, category_filter: str = None) -> list:
    """Read-only optional recall. Unavailable backend => visible warning and []."""
    try:
        index, vectors = _load_store()
        if not index or top_k <= 0:
            return []
        query_vector = _validate_vector(get_embedding(query), vectors.shape[1])
        results = []
        for key, meta in index.items():
            if meta.get('_deleted') or (category_filter and meta.get('category') != category_filter):
                continue
            results.append({'exp_id': meta.get('exp_id', key),
                'score': cosine_similarity(query_vector, vectors[meta['_idx']]),
                'category': meta.get('category', ''), 'type': meta.get('type', ''),
                'file_path': _source_path(meta.get('category', ''), meta.get('type', ''), meta.get('file_path')),
                'source': 'semantic_vector'})
        results.sort(key=lambda row: row['score'], reverse=True)
        return results[:top_k]
    except Exception as exc:
        _warn('semantic_search', exc)
        return []


def stats() -> dict:
    try:
        index, vectors = _load_store()
        active = {k: v for k, v in index.items() if not v.get('_deleted')}
        by_category, by_type = {}, {}
        for meta in active.values():
            category, exp_type = meta.get('category', 'unknown'), meta.get('type', 'unknown')
            by_category[category] = by_category.get(category, 0) + 1
            by_type[exp_type] = by_type.get(exp_type, 0) + 1
        return {'status': 'ok', 'total_vectors': int(vectors.shape[0]), 'active_entries': len(active),
                'embedding_dim': int(vectors.shape[1]) if vectors.shape[0] else 0,
                'by_category': by_category, 'by_type': by_type}
    except Exception as exc:
        _warn('stats', exc)
        return {'status': 'unavailable', 'error': str(exc), 'total_vectors': 0,
                'active_entries': 0, 'embedding_dim': 0, 'by_category': {}, 'by_type': {}}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='向量存储引擎')
    subparsers = parser.add_subparsers(dest='command')
    sp = subparsers.add_parser('search', help='语义检索')
    sp.add_argument('query')
    sp.add_argument('--top-k', type=int, default=5)
    sp.add_argument('--category', default=None)
    ap = subparsers.add_parser('add', help='添加经验向量')
    ap.add_argument('--id', required=True)
    ap.add_argument('--text', required=True)
    ap.add_argument('--category', required=True)
    ap.add_argument('--type', required=True, choices=['感性', '理性'])
    ap.add_argument('--file-path', default=None)
    subparsers.add_parser('stats', help='统计信息')
    args = parser.parse_args()
    if args.command == 'search':
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            rows = semantic_search(args.query, top_k=args.top_k, category_filter=args.category)
        print(json.dumps({'query': args.query, 'results': rows,
            'status': 'unavailable' if caught else 'ok', 'warnings': [str(w.message) for w in caught]},
            ensure_ascii=False, indent=2))
        sys.exit(1 if caught else 0)
    elif args.command == 'add':
        position = add_experience(args.id, args.text, args.category, args.type, file_path=args.file_path)
        print(json.dumps({'status': 'ok' if position >= 0 else 'error', 'exp_id': args.id}, ensure_ascii=False))
        sys.exit(0 if position >= 0 else 1)
    elif args.command == 'stats':
        result = stats()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result['status'] == 'ok' else 1)
    else:
        parser.print_help()
