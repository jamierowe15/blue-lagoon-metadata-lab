# SPDX-License-Identifier: MIT
# Only the program itself: no shell, no package manager, nothing to exploit.
FROM scratch
COPY bin/lagoon-api /lagoon-api
USER 65532:65532
ENTRYPOINT ["/lagoon-api"]
