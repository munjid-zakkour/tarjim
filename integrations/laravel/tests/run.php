<?php
/**
 * Runs TarjimService without Laravel: a minimal Process facade really executes the
 * commands. `php run.php` uses fake-tarjim; `TARJIM_REAL_BINARY=/path/to/tarjim`
 * also checks that the real CLI accepts every flag the service builds (--dry-run,
 * no network). Exit code 0 = all passed.
 */

namespace Illuminate\Support\Facades {
    final class Process
    {
        public static function timeout(int $seconds): PendingProcess
        {
            return new PendingProcess();
        }
    }

    final class PendingProcess
    {
        public function run(array $cmd): ProcessResult
        {
            $p    = proc_open($cmd, [1 => ['pipe', 'w'], 2 => ['pipe', 'w']], $pipes);
            $out  = stream_get_contents($pipes[1]);
            $err  = stream_get_contents($pipes[2]);
            $code = proc_close($p);

            return new ProcessResult($code, $out, $err);
        }
    }

    final class ProcessResult
    {
        public function __construct(private int $code, private string $out, private string $err) {}
        public function successful(): bool { return $this->code === 0; }
        public function output(): string { return $this->out; }
        public function errorOutput(): string { return $this->err; }
    }
}

namespace {
    use App\Services\TarjimService;

    function config(string $key, $default = null) { return $default; }
    function storage_path(string $p = ''): string { return sys_get_temp_dir() . '/' . $p; }

    require __DIR__ . '/../app/Services/TarjimService.php';

    $failures = 0;
    function check(string $what, bool $ok): void
    {
        global $failures;
        echo ($ok ? 'ok   ' : 'FAIL ') . $what . PHP_EOL;
        $failures += $ok ? 0 : 1;
    }
    function fake(string $stdout, int $exit = 0, string $stderr = ''): void
    {
        putenv('FAKE_STDOUT=' . $stdout);
        putenv('FAKE_EXIT=' . $exit);
        putenv('FAKE_STDERR=' . $stderr);
    }
    function recorded(): array
    {
        return json_decode(file_get_contents(getenv('FAKE_ARGV_FILE')), true);
    }

    $rec = tempnam(sys_get_temp_dir(), 'tarjim_argv_');
    putenv('FAKE_ARGV_FILE=' . $rec);
    $svc = new TarjimService(__DIR__ . '/fake-tarjim', '/out');

    // get(): every option becomes the right flag; the JSON job comes back decoded
    fake('{"id":"abc","state":"completed","files":["/out/v.mp4","/out/v.ar.srt"],"error":""}');
    $job = $svc->get('https://e.com/v', [
        'name' => 'المحاضرة 01', 'mode' => 'both', 'langs' => 'ar.*,en.*', 'dual' => true,
        'max_height' => 1080, 'sub_offset' => -0.5, 'hw' => true, 'clean_subs' => true,
        'audio' => 'mp3', 'subs' => ['ar' => 'https://e.com/a.vtt', 'https://e.com/b.srt'],
        'whisper' => false, 'keep' => true,
    ]);
    $argv = recorded()['argv'];
    check('get returns the job', $job['id'] === 'abc' && $job['files'][1] === '/out/v.ar.srt');
    check('get argv', $argv === ['get', 'https://e.com/v', '--json', '-o', '/out',
        '-n', 'المحاضرة 01', '-m', 'both', '-l', 'ar.*,en.*', '-q', '1080', '--sub-offset', '-0.5',
        '--dual', 'ar+en', '-a', '--audio-format', 'mp3', '--hw', '--clean-subs',
        '--sub-file', 'ar=https://e.com/a.vtt', '--sub-file', 'https://e.com/b.srt']);

    // a failed job: exit 1 with its JSON -> the job's own error is the exception message
    fake('{"id":"x","state":"failed","files":[],"error":"HTTP Error 403: Forbidden"}', 1, 'noise');
    try {
        $svc->get('https://e.com/v');
        check('failure throws', false);
    } catch (RuntimeException $e) {
        check('failure throws with the job error', str_contains($e->getMessage(), '403'));
    }
    fake('not json', 2, 'boom on stderr');
    try {
        $svc->get('https://e.com/v');
        check('garbage throws', false);
    } catch (RuntimeException $e) {
        check('no JSON -> stderr is the reason', str_contains($e->getMessage(), 'boom on stderr'));
    }

    // course(): manifest file + numbered, both/hw defaults; temp file removed
    fake('[{"state":"completed","files":["/out/01 - a.mp4"]},{"state":"failed","error":"x"}]');
    $res = $svc->course([['name' => 'a', 'video' => 'https://e.com/1', 'subs' => ['ar' => 'https://e.com/1.vtt']],
                         ['video' => 'https://e.com/2']], ['dual' => 'ar+en'], 'Revenue');
    $r = recorded();
    check('course argv', array_slice($r['argv'], 2) === ['--json', '--number', '-m', 'both', '--dual', 'ar+en', '--hw']);
    check('course manifest', $r['manifest']['outdir'] === '/out' && $r['manifest']['name'] === 'Revenue'
        && $r['manifest']['lectures'][0]['subs']['ar'] === 'https://e.com/1.vtt');
    check('course ok only if every lecture completed', $res['ok'] === false && count($res['results']) === 2);
    check('course manifest file removed', ! file_exists($r['argv'][1]));

    fake("tarjim 2.0.0\n");
    check('version', $svc->version() === 'tarjim 2.0.0');

    // The real CLI must accept every flag the service builds (dry run: no download).
    if ($real = getenv('TARJIM_REAL_BINARY')) {
        $flags = (fn (array $o) => $this->flags($o))->call($svc, [
            'name' => 'المحاضرة 01', 'mode' => 'both', 'langs' => 'ar.*,en.*', 'dual' => 'ar+en',
            'cookies' => 'none', 'preset' => 'study', 'clip' => '0:10-0:20', 'max_height' => 1080,
            'max_size' => 64, 'sub_offset' => -0.5, 'crf' => 20, 'gen_langs' => 'fr', 'audio' => 'mp3',
            'hw' => true, 'clean_subs' => true, 'whisper' => true, 'sponsorblock' => true,
            'thumbnail' => true, 'no_archive' => true, 'subs' => ['ar' => 'https://e.com/a.vtt'],
        ]);
        $out = (new Illuminate\Support\Facades\PendingProcess())->run(
            [$real, 'get', 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', '--dry-run', '-o', sys_get_temp_dir(), ...$flags]);
        check('real tarjim accepts every flag', $out->successful() && str_contains($out->output(), 'yt-dlp'));
        if (! $out->successful()) {
            echo $out->errorOutput(), PHP_EOL;
        }
    }

    @unlink($rec);
    echo $failures ? "$failures failed\n" : "all passed\n";
    exit($failures ? 1 : 0);
}
