# Atomic file replacement

Writers write to a temporary file in the same directory, verify it, then rename it over the target.
Readers therefore never observe a half-written file.
