# THIS FILE IS PART OF THE CYLC WORKFLOW ENGINE.
# Copyright (C) Earth Sciences New Zealand & British Crown (Met Office)
# & Contributors.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from pathlib import Path
from subprocess import PIPE, Popen
from types import SimpleNamespace


def get_paths(workflow_src_dir):
    cylc_src_dir = Path(workflow_src_dir).parents[1].absolute()
    return SimpleNamespace(
        cylc_wc=cylc_src_dir,
        ctb=Path(cylc_src_dir, 'etc', 'bin', 'run-functional-tests'),
    )


def get_platforms():
    stdout = Popen(
        ['cylc', 'config', '--platform-names'], text=True, stdout=PIPE
    ).communicate()[0]
    return [
        platform.strip()
        for platform in stdout.splitlines()
        if platform.startswith('_')
        and not platform.startswith('_local')
    ]
