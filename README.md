# common-skill

Personal Cursor Agent Skills shared across projects.

## Skills

| Skill | Description |
|-------|-------------|
| [layered-archify](layered-archify/SKILL.md) | Layered architecture diagrams with Archify (HTML + Draw.io export) |
| [drawio-flowchart](drawio-flowchart/SKILL.md) | Top-down flowcharts via draw.io XML (semantic colors, legend, orthogonal edges) |
| [statemachine-drawio](statemachine-drawio/SKILL.md) | UML state machines in draw.io (YAML single source, absolute waypoints, lane crossing validation) |

## Install

Copy or symlink a skill into Cursor skills directory:

```bash
# Personal (all projects)
xcopy /E /I layered-archify "%USERPROFILE%\.cursor\skills\layered-archify"

# Or project-local
xcopy /E /I layered-archify .cursor\skills\layered-archify
```

## Repository

https://github.com/Barlader/common-skill
