<div class="space-y-4 text-sm">
    <pre class="whitespace-pre-wrap rounded-lg bg-gray-50 p-3 font-mono text-xs dark:bg-gray-900">{{ $job->error }}</pre>

    <div>
        <p class="font-medium">الأسباب الشائعة · Common causes</p>
        <ul class="mt-1 list-disc ps-5 text-gray-600 dark:text-gray-400">
            <li>403 / expired: signed links (Coursera, CloudFront) expire — paste a fresh link and queue again.</li>
            <li>not installed / command not found: set TARJIM_BINARY to the absolute path from <code>which tarjim</code>.</li>
            <li>timeout: raise TARJIM_TIMEOUT and <code>queue:work --timeout</code> together.</li>
            <li>libass / subtitles: run <code>tarjim doctor</code> on the server.</li>
        </ul>
    </div>
</div>
