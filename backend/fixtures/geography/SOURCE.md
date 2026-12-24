# Nepal geography snapshot

Source: https://github.com/bibekoli/local-levels-of-nepal-dataset
Revision: `0f39a22f4266a8dd1508470b37ed9feb058bfa08`.

The four JSON files are preserved as downloaded. This is a user-selected community dataset, not a claim of government certification. Its files contain 7 provinces, 77 districts, 753 local levels and ward counts totalling 6,743. Ward numbers are expanded from 1 through each supplied `ward_count`; individual ward boundaries/names are not provided.

Import with `python backend/manage.py seed_geography` after `seed_taxonomy`. Imports are transactional and idempotent. Dataset IDs are namespaced reference codes, not assumed official codes. Existing pilot Kathmandu/Lalitpur district rows are renamed in place to preserve profile and coverage foreign keys. No source record is fetched at application runtime.

No license file was present in this snapshot. Attribution is retained; redistribution rights should be clarified before a public release.
