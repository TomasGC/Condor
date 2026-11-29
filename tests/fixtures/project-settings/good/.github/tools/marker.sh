#!/usr/bin/env bash
# Adds a command to PATH, which a later step must find.
mkdir -p "$RUNNER_TEMP/marker-bin"
printf '#!/usr/bin/env bash\necho marker-ran\n' > "$RUNNER_TEMP/marker-bin/condor-marker"
chmod +x "$RUNNER_TEMP/marker-bin/condor-marker"
echo "$RUNNER_TEMP/marker-bin" >> "$GITHUB_PATH"
