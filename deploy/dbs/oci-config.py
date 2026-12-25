#!/usr/bin/env python3
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Print the config digest of a single-platform OCI image archive."""

import json
import sys
import tarfile

with tarfile.open(sys.argv[1], "r:") as archive:
    with archive.extractfile("index.json") as index_file:
        [manifest] = json.load(index_file)["manifests"]
    manifest_blob = "blobs/" + manifest["digest"].replace(":", "/")
    with archive.extractfile(manifest_blob) as manifest_file:
        print(json.load(manifest_file)["config"]["digest"])
