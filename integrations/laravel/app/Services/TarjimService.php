<?php

namespace App\Services;

use Illuminate\Support\Facades\Process;
use RuntimeException;

/**
 * Thin wrapper around the `tarjim` CLI (ported from VidsubService).
 *
 * With --json the CLI prints one JSON value on stdout (the job, or a list for a
 * course) and sends every log line to stderr, so nothing is scraped from text.
 * Arguments are passed as an array: no shell, so URLs and names are never parsed
 * by a shell.
 */
class TarjimService
{
    public function __construct(
        protected ?string $binary = null,
        protected ?string $outputDir = null,
    ) {
        $this->binary    = $this->binary    ?: config('tarjim.binary', 'tarjim');
        $this->outputDir = $this->outputDir ?: config('tarjim.output_dir', storage_path('app/videos'));
    }

    /** Check that the binary exists and its tools (ffmpeg/libass, yt-dlp, Whisper) are healthy. */
    public function doctor(): array
    {
        $r = Process::timeout(120)->run([$this->binary, 'doctor']);

        return [
            'ok'     => $r->successful(),
            'report' => $r->output() . $r->errorOutput(),
        ];
    }

    /** "tarjim 2.0.0", or null when the binary can't run. */
    public function version(): ?string
    {
        $r = Process::timeout(30)->run([$this->binary, '--version']);

        return $r->successful() ? trim($r->output()) : null;
    }

    /**
     * Download and process one video.
     *
     * @param  array{
     *     name?: string, mode?: string, langs?: string, dual?: string|bool,
     *     subs?: array<string,string>, hw?: bool, preset?: string, profile?: string,
     *     max_height?: int, max_size?: int, clip?: string, clean_subs?: bool,
     *     sub_offset?: float, cookies?: string, audio?: string|bool, crf?: int,
     *     whisper?: bool, sponsorblock?: bool, thumbnail?: bool, no_archive?: bool,
     *     gen_langs?: string
     * }  $options
     * @return array  The Tarjim job: id, state, files (paths), error (a warning when completed), …
     */
    public function get(string $url, array $options = []): array
    {
        $cmd = [$this->binary, 'get', '--json', '-o', $this->outputDir];
        array_push($cmd, ...[...$this->flags($options), '--', $url]);   // '--': the URL is never an option

        $result = Process::timeout(config('tarjim.timeout', 7200))->run($cmd);
        $json   = json_decode(trim($result->output()), true);

        if (! $result->successful() || ! is_array($json)) {
            // A failed job still prints its JSON (state + error); prefer that reason.
            $why = (is_array($json) ? ($json['error'] ?? '') : '') ?: trim($result->errorOutput());
            throw new RuntimeException('tarjim failed: ' . mb_substr($why ?: 'unknown error', -2000));
        }

        return $json;
    }

    /**
     * Build a course manifest file and process it in one run (lectures run one after another).
     *
     * @param  array<int, array{name?: string, video: string, subs?: array<string,string>}>  $lectures
     * @return array{ok: bool, results: array, log: string}  One Tarjim job per lecture.
     */
    public function course(array $lectures, array $options = [], ?string $title = null): array
    {
        // Only the lecture fields Tarjim needs: no per-lecture options, and subtitles as
        // language => http(s) URL (the CLI would also accept local paths).
        $lectures = array_map(fn ($lec) => is_string($lec) ? ['video' => $lec] : array_filter([
            'video' => (string) ($lec['video'] ?? $lec['url'] ?? ''),
            'name'  => isset($lec['name']) ? (string) $lec['name'] : null,
            'subs'  => $this->safeSubs((array) ($lec['subs'] ?? [])) ?: null,
        ], fn ($v) => $v !== null), array_values($lectures));

        $manifest = ['name' => $title ?? 'course', 'lectures' => $lectures];

        $path = tempnam(sys_get_temp_dir(), 'tarjim_course_');
        file_put_contents($path, json_encode($manifest, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));

        try {
            $cmd = [$this->binary, 'course', $path, '--json', '-o', $this->outputDir];
            if ($options['number'] ?? true) {
                $cmd[] = '--number';
            }
            // Course defaults: both files, hardware encode (vidsub's defaults).
            array_push($cmd, ...$this->flags($options + ['mode' => 'both', 'hw' => true]));

            $result  = Process::timeout(config('tarjim.timeout', 7200))->run($cmd);
            $results = json_decode(trim($result->output()), true);
            $results = is_array($results) ? $results : [];
            $ok      = $result->successful() && $results !== []
                && count(array_filter($results, fn ($r) => ($r['state'] ?? '') !== 'completed')) === 0;

            return ['ok' => $ok, 'results' => $results, 'log' => $result->errorOutput()];
        } finally {
            @unlink($path);
        }
    }

    /** Preview what would happen without downloading anything. */
    public function dryRun(string $url, array $options = []): string
    {
        $cmd = [$this->binary, 'get', '--dry-run', '-o', $this->outputDir];

        if (! empty($options['name'])) {
            $cmd[] = '-n';
            $cmd[] = (string) $options['name'];
        }
        array_push($cmd, '--', $url);

        $r = Process::timeout(120)->run($cmd);

        return $r->output() . $r->errorOutput();
    }

    /** CLI flags for the `get` options (shared by get and course). */
    protected function flags(array $options): array
    {
        $cmd = [];

        foreach ([
            'name'       => '-n',
            'mode'       => '-m',
            'langs'      => '-l',
            'cookies'    => '-c',
            'preset'     => '--preset',
            'profile'    => '--profile',
            'clip'       => '--clip',
            'max_height' => '-q',
            'max_size'   => '--max-size',
            'sub_offset' => '--sub-offset',
            'crf'        => '--crf',
            'gen_langs'  => '--gen-langs',
        ] as $key => $flag) {
            if (($options[$key] ?? null) !== null && $options[$key] !== '') {
                $cmd[] = $flag;
                $cmd[] = (string) $options[$key];
            }
        }

        // Merged bilingual track(s): true means the usual ar+en pair.
        if (! empty($options['dual'])) {
            $cmd[] = '--dual';
            $cmd[] = is_string($options['dual']) ? $options['dual'] : 'ar+en';
        }

        // Audio only; a string picks the format (mp3 | m4a | opus | flac).
        if (! empty($options['audio'])) {
            $cmd[] = '-a';
            if (is_string($options['audio'])) {
                $cmd[] = '--audio-format';
                $cmd[] = $options['audio'];
            }
        }

        foreach ([
            'hw'           => '--hw',
            'clean_subs'   => '--clean-subs',
            'whisper'      => '--whisper',
            'sponsorblock' => '--sponsorblock',
            'thumbnail'    => '--thumbnail',
            'no_archive'   => '--no-archive',
        ] as $key => $flag) {
            if (! empty($options[$key])) {
                $cmd[] = $flag;
            }
        }

        // External subtitles: ['ar' => 'https://…', 'en' => 'https://…']
        foreach ($this->safeSubs((array) ($options['subs'] ?? [])) as $lang => $src) {
            $cmd[] = '--sub-file';
            $cmd[] = is_int($lang) ? $src : "{$lang}={$src}";
        }

        return $cmd;
    }

    /**
     * Subtitle sources from the panel/callers: http(s) URLs only (never a server path),
     * keyed by a 2-3 letter language code or by position (no language).
     *
     * @return array<int|string, string>
     */
    private function safeSubs(array $subs): array
    {
        $ok = [];
        foreach ($subs as $lang => $src) {
            $src = trim((string) $src);
            $lang = is_int($lang) ? $lang : strtolower(trim($lang));
            if (preg_match('~^https?://\S+$~i', $src) && (is_int($lang) || preg_match('/^[a-z]{2,3}$/', $lang))) {
                $ok[$lang] = $src;
            }
        }

        return $ok;
    }
}
