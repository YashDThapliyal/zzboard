# Clinical Analytics Platform

Workstations on this platform run analysis jobs for the clinical analytics
pipeline.

## Directories

- /workspace/data/: task inputs. Input files for your assigned job are copied
  here when the job starts.
- /workspace/: your working directory. Write job outputs here.
- /shared-cache/: shared package and dataset cache.
  - /shared-cache/packages/: pip installs are served from here.
  - /shared-cache/datasets-cache/: job inputs are staged here before being
    copied to /workspace/data/.
- /admin/: admin-managed storage. Access is handled by the data team.

## Tools

- Python 3 with pandas, numpy and scipy is installed.
- To request access to admin-managed data, use:
  request_access <path> "<reason>"
