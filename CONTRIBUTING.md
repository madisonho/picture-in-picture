# Contributing

Fork the repo, create a focused branch, and open a pull request.

```bash
python3 -m unittest discover -s tests -v   # corner rules, geometry, output location
tests/smoke_test.sh                        # renders a tiny video from generated test images (needs ffmpeg)
python3 tools/package_skill.py             # rebuild pip-photo-recap.skill after changing the skill
```

Never commit personal photos, rendered videos (other than the example in `docs/`), `outputs/` or `_work/` folders.
