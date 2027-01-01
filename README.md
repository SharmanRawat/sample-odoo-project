# TransitOps (Odoo 20.0 module)

Just practicing the project workflow of the Odoo and practicing the understanding of the odoo code.

## Repo layout
This repository **is** the Odoo addon `transitops` (`__manifest__.py` is at the repository root).

## How to run locally (for contributors)
1. Put this folder inside your Odoo `addons` directory as `transitops`:
   ```bash
   cd /path/to/odoo-src/addons
   git clone https://github.com/SharmanRawat/sample-odoo-project.git transitops
   ```
2. Start Odoo 20.0 (using your own venv and DB user):
   ```bash
   cd /path/to/odoo-src
   ../odoo-venv/bin/python3 odoo-bin -d transitops_dev -i transitops \
     --db_user=<your_db_user> --addons-path=addons --stop-after-init
   ../odoo-venv/bin/python3 odoo-bin -d transitops_dev \
     --db_user=<your_db_user> --addons-path=addons
   ```
   (Or put this folder anywhere and pass `--addons-path=addons,/path/to/parent/of/transitops`.)

3. Open `http://localhost:8069` (fresh DB default login: `admin` / `admin`).

## Git workflow
- `main` is the stable backbone.
- Each feature/module is built on a `feature/<name>` branch.
- Open a Pull Request on GitHub, review, resolve conflicts, then merge into `main`.
