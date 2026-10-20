"""puts hw1/mr-irrational/src on sys.path so its modules import plain.

The folder name has a dash (`mr-irrational`), so it can never be a
dotted package name; the friends' folders could import normally, this
one cannot. conftest.py runs before the test modules, so `gateway`,
`decide` and `app` resolve.
"""

import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
_SRC = _HERE / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

# also make sure pytest actually collects here
sys.path.insert(0, str(_HERE))
