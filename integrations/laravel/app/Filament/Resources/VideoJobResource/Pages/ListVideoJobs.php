<?php

namespace App\Filament\Resources\VideoJobResource\Pages;

use App\Filament\Resources\VideoJobResource;
use Filament\Actions\CreateAction;
use Filament\Resources\Pages\ListRecords;

class ListVideoJobs extends ListRecords
{
    protected static string $resource = VideoJobResource::class;

    protected function getHeaderActions(): array
    {
        return [CreateAction::make()];
    }
}
