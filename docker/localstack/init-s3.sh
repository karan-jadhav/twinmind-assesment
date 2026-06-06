#!/usr/bin/env bash
set -euo pipefail

bucket="${S3_BUCKET:-twinmind-memory}"

awslocal s3 mb "s3://${bucket}" >/dev/null 2>&1 || true
