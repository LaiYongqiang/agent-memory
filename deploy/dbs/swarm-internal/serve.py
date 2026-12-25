# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run the upstream trusted service with the DBS HTTP shutdown lifecycle."""

import sys

from upstream_serve import main

from jiuwen_memory_entry.http_server.__main__ import _cli_termination

if __name__ == "__main__":
    with _cli_termination():
        main(sys.argv[1])
