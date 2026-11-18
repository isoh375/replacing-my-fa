import os

# Tests never write to data/; the ones that need a database make their own.
os.environ.setdefault("FA_NO_DISK", "1")
