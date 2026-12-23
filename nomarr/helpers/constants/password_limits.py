"""Limits on the admin password."""

# bcrypt only reads the first 72 bytes and the library refuses longer input, so a longer
# password would be rejected at hashing time and could never sign in.
MAX_PASSWORD_BYTES = 72
