<?php

namespace App\Jobs;

use App\Models\VideoJob;
use App\Services\TarjimService;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Throwable;

class ProcessVideoJob implements ShouldQueue
{
    use Queueable;

    /** Seconds; keep `queue:work --timeout` at least TARJIM_TIMEOUT. */
    public int $timeout = 7200;

    /** Signed links expire: one retry is enough, more just fails slower. */
    public int $tries = 2;

    public function __construct(public VideoJob $video)
    {
        $this->timeout = (int) config('tarjim.timeout', 7200);
    }

    public function handle(TarjimService $tarjim): void
    {
        $this->video->forceFill(['status' => VideoJob::STATUS_PROCESSING, 'error' => null])->save();
        $started = microtime(true);

        try {
            $job = $tarjim->get($this->video->url, $this->video->tarjimOptions());
        } catch (Throwable $e) {
            if ($this->attempts() < $this->tries) {   // the queue retries it: say so, not "processing"
                $this->video->forceFill([
                    'status' => VideoJob::STATUS_PENDING,
                    'error'  => 'retrying after: ' . mb_substr($e->getMessage(), 0, 2000),
                ])->save();
            }
            throw $e;
        }
        $files = array_values(array_filter((array) ($job['files'] ?? []), 'is_string'));
        // The main output: the burned copy when there is one (hard/both), else the download.
        $video = collect($files)->first(fn ($f) => str_ends_with($f, '.burned.mp4'))
            ?? collect($files)->first(fn ($f) => preg_match('/\.(mp4|mkv|webm|mov|m4a|mp3|opus|flac)$/i', $f));

        $this->video->forceFill([
            'status'           => VideoJob::STATUS_DONE,
            'tarjim_id'        => $job['id'] ?? null,
            'files'            => $files,
            // movie.ar.srt, movie.ar+en.srt -> ar, ar+en
            'tracks'           => collect($files)
                ->map(fn ($f) => preg_match('/\.([a-z]{2,3}(?:[-+][a-z]{2,3})?)\.srt$/i', $f, $m) ? $m[1] : null)
                ->filter()->unique()->values()->all(),
            'size_mb'          => $video && is_file($video) ? round(filesize($video) / 1048576, 1) : null,
            'duration_seconds' => (int) round(microtime(true) - $started),
            'error'            => ($job['error'] ?? '') ?: null,   // a warning (e.g. no Arabic track)
        ])->save();
    }

    public function failed(?Throwable $e): void
    {
        $this->video->forceFill([
            'status' => VideoJob::STATUS_FAILED,
            'error'  => $e ? mb_substr($e->getMessage(), 0, 5000) : 'unknown error',
        ])->save();
    }
}
