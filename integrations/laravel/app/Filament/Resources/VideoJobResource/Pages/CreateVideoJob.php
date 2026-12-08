<?php

namespace App\Filament\Resources\VideoJobResource\Pages;

use App\Filament\Resources\VideoJobResource;
use Filament\Resources\Pages\CreateRecord;

class CreateVideoJob extends CreateRecord
{
    protected static string $resource = VideoJobResource::class;

    /** Signed links expire quickly: queue right after saving. */
    protected function afterCreate(): void
    {
        VideoJobResource::queue($this->record);
    }

    protected function getRedirectUrl(): string
    {
        return static::getResource()::getUrl('index');
    }
}
