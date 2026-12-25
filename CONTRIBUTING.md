# Contributing

Thank you for helping. Pull requests written with an AI agent are welcome, and the same bar applies to every change.

1. For anything larger than a small fix, open an issue first, so we agree on the approach.
2. Read [AGENTS.md](AGENTS.md). It is the one set of instructions for people and coding agents.
3. Run the tests and the evals before you push. A change that lowers an eval score is not merged. They do not test
   the instructions, so if you change `AGENTS.md`, `AUTHORING.md` or a skill, also do this check by hand. Write one
   ASCII diagram and a list of its facts. Give the diagram, but not the list, to a fresh agent session with the old
   text and to another with the new text. A run passes when the build prints 0 problems, every fact is in the figure
   or its alt text, the alt text has 80 to 200 words, and the agent read the PNG. Put both results in the pull
   request.
4. Keep each change small, and say in the pull request what you verified and how.

This project improves itself: its evals and its scheduled improvement loop propose changes too. A person reviews
every change before it is merged.
