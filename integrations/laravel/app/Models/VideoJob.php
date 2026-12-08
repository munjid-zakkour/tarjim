<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class VideoJob extends Model
{
    public const STATUS_PENDING    = 'pending';
    public const STATUS_PROCESSING = 'processing';
    public const STATUS_DONE       = 'done';
    public const STATUS_FAILED     = 'failed';

    protected $fillable = [
        'title', 'url', 'preset', 'mode', 'langs', 'dual', 'max_height', 'sub_offset',
        'hw', 'clean_subs', 'subs',
    ];

    protected function casts(): array
    {
        return [
            'subs'       => 'array',
            'files'      => 'array',
            'tracks'     => 'array',
            'hw'         => 'boolean',
            'clean_subs' => 'boolean',
            'sub_offset' => 'float',
            'size_mb'    => 'float',
        ];
    }

    /** Options for TarjimService::get(). */
    public function tarjimOptions(): array
    {
        return array_filter([
            'name'       => $this->title,
            'preset'     => $this->preset,
            'mode'       => $this->mode,
            'langs'      => $this->langs,
            'dual'       => $this->dual,
            'max_height' => $this->max_height,
            'sub_offset' => $this->sub_offset ?: null,
            'hw'         => $this->hw,
            'clean_subs' => $this->clean_subs,
            'subs'       => $this->subs ?: null,
        ], fn ($v) => $v !== null && $v !== '' && $v !== false);
    }
}
