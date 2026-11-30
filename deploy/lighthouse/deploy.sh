#!/usr/bin/env bash
# easydeal.com.cn now runs on the Beijing Lighthouse server; the Singapore server is stopped.
# This name is kept so old notes still work: it runs deploy_beijing.sh with the same arguments.
exec "$(dirname "$0")/deploy_beijing.sh" "$@"
