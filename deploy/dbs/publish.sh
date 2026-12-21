#!/usr/bin/env bash
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
set -euo pipefail

artifact_dir=${1:?Pass the GitHub Actions artifact directory.}
repository=${IMAGE_REPOSITORY:?Set IMAGE_REPOSITORY.}
revision=${DBS_SOURCE_COMMIT:?Set DBS_SOURCE_COMMIT.}
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]

export REGCTL_CONFIG="$RUNNER_TEMP/regctl.json"
regctl config set --docker-cred
regctl registry set docker.io --blob-chunk 8388608 --blob-max 8388608

declare -A manifests
for arch in amd64 arm64; do
  artifact="$artifact_dir/dbs-image-$arch"
  platform_ref="$repository:$revision-$arch"
  regctl image import "$platform_ref" "$artifact/image.tar"
  digest="$(regctl image digest "$platform_ref" --platform "linux/$arch")"
  registry_config="$(regctl manifest get "$repository@$digest" --format raw-body | jq -er '.config.digest')"
  test "$registry_config" = "$(cat "$artifact/config-digest")"
  manifests["$arch"]="$digest"
done

image="$repository:$revision"
docker buildx imagetools create --tag "$image" \
  "$repository@${manifests[amd64]}" "$repository@${manifests[arm64]}"

regctl manifest get "$image" --format raw-body |
  jq -e --arg amd64 "${manifests[amd64]}" --arg arm64 "${manifests[arm64]}" '
    .manifests
    | length == 2 and all(.[]; .platform.os == "linux")
      and (map({key: .platform.architecture, value: .digest}) | from_entries)
        == {amd64: $amd64, arm64: $arm64}
  '
index_digest="$(regctl image digest "$image" --require-list)"
printf 'Image: %s\nIndex digest: %s\n' "$image" "$index_digest"
printf '### DBS image\n\n- Pull: `docker pull %s`\n- Index: `%s`\n- Platforms: `linux/amd64`, `linux/arm64`\n' \
  "$image" "$index_digest" >> "$GITHUB_STEP_SUMMARY"

if [ -n "${DBS_RELEASE_TAG:-}" ]; then
  release_image="$repository:$DBS_RELEASE_TAG"
  docker buildx imagetools create --tag "$release_image" "$repository@$index_digest"
  test "$(regctl image digest "$release_image" --require-list)" = "$index_digest"
  printf 'Release image: %s\n' "$release_image"
  printf -- '- Release pull: `docker pull %s`\n' "$release_image" >> "$GITHUB_STEP_SUMMARY"
fi
