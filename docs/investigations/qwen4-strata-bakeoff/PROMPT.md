# Bake-off prompt (frozen)

Identical user message for every timed trial on every arm.

````
Implement a thread-safe in-memory cache in Python 3 as a single file.

Requirements:
1. Class `LRUTTLCache` with `__init__(self, max_items: int)`.
2. `get(self, key)` → value or `None`.
3. `set(self, key, value, ttl_seconds: float | None = None)` — optional per-entry TTL from the moment of `set`.
4. Capacity `max_items`. When inserting and full, evict the least-recently-used entry among non-expired entries (expired entries may be dropped lazily on access or eagerly — document which in a short module docstring).
5. `stats(self) -> dict` with integer keys: `hits`, `misses`, `evictions`, `expired_removals`.
6. Under `if __name__ == "__main__":`, run assertions that verify:
   - basic hit/miss counting
   - LRU eviction order when at capacity (no TTLs)
   - TTL expiry: after sleeping past ttl, `get` returns None, counts as a miss, and increments `expired_removals`
7. Stdlib only. No network. Prefer clarity over micro-optimizations.

Keep any internal reasoning brief. Output ONLY the complete Python source file
inside one markdown code fence labeled python. No prose before or after the fence.
````

## Scoring

1. Extract the first ```python … ``` fence from the assistant message (or the whole message if it is already raw Python).
2. Write to a temp `.py` file and run: `python3 that_file.py` (the embedded `__main__` self-test).
3. **Pass** = process exit code 0 within 30s. **Fail** = non-zero, timeout, or no extractable code.

See `score_response.py`.
