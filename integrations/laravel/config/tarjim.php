<?php

return [
    // Absolute path: queue workers often run with a short PATH (`which tarjim`).
    'binary'     => env('TARJIM_BINARY', 'tarjim'),
    'output_dir' => env('TARJIM_OUTPUT_DIR', storage_path('app/videos')),
    // Seconds for one video. `queue:work --timeout` must be at least this.
    'timeout'    => (int) env('TARJIM_TIMEOUT', 7200),
];
