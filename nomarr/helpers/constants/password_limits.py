"""Limits on the admin password."""

#: Fewest characters of a password a person chooses (OWASP ASVS 5.0.0, 6.2.1).
MIN_PASSWORD_LENGTH = 8

# bcrypt only reads the first 72 bytes and the library refuses longer input, so a longer
# password would be rejected at hashing time and could never sign in.
MAX_PASSWORD_BYTES = 72
