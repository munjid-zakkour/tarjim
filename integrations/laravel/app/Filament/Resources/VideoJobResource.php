<?php

namespace App\Filament\Resources;

use App\Filament\Resources\VideoJobResource\Pages;
use App\Jobs\ProcessVideoJob;
use App\Models\VideoJob;
use BackedEnum;
use Filament\Actions\Action;
use Filament\Actions\BulkAction;
use Filament\Actions\BulkActionGroup;
use Filament\Actions\DeleteAction;
use Filament\Actions\DeleteBulkAction;
use Filament\Actions\EditAction;
use Filament\Forms\Components\KeyValue;
use Filament\Forms\Components\Select;
use Filament\Forms\Components\Textarea;
use Filament\Forms\Components\TextInput;
use Filament\Forms\Components\Toggle;
use Filament\Notifications\Notification;
use Filament\Resources\Resource;
use Filament\Schemas\Components\Group;
use Filament\Schemas\Components\Section;
use Filament\Schemas\Schema;
use Filament\Support\Icons\Heroicon;
use Filament\Tables\Columns\TextColumn;
use Filament\Tables\Filters\SelectFilter;
use Filament\Tables\Table;
use Illuminate\Support\Collection;

/** Filament 4/5 panel for Tarjim downloads (ported from vidsub's VideoJobResource). */
class VideoJobResource extends Resource
{
    protected static ?string $model = VideoJob::class;

    protected static string|BackedEnum|null $navigationIcon = Heroicon::OutlinedFilm;

    protected static ?string $navigationLabel = 'Video Downloads';

    protected static ?string $modelLabel = 'video job';

    public static function getNavigationBadge(): ?string
    {
        $pending = VideoJob::whereIn('status', [
            VideoJob::STATUS_PENDING,
            VideoJob::STATUS_PROCESSING,
        ])->count();

        return $pending ? (string) $pending : null;
    }

    public static function form(Schema $schema): Schema
    {
        return $schema->components([
            Section::make('Source')
                ->columns(2)
                ->schema([
                    TextInput::make('title')
                        ->label('Output name')
                        ->helperText('Leave empty to use the video title.')
                        ->maxLength(200),

                    Select::make('preset')
                        ->options([
                            'archive'  => 'archive — highest quality',
                            'share'    => 'share — 1080p',
                            'social'   => 'social — burned subs',
                            'whatsapp' => 'whatsapp — ≤64MB',
                            'study'    => 'study — soft + burned',
                            'coursera' => 'coursera — lectures, ar+en',
                        ])
                        ->placeholder('none'),

                    Textarea::make('url')
                        ->label('Video URL')
                        ->required()
                        ->rules(['url:http,https'])   // Textarea has no ->url()
                        ->rows(2)
                        ->columnSpanFull()
                        ->helperText('Signed links (Coursera/CloudFront) expire quickly — they are queued as soon as you save.'),
                ]),

            Section::make('External subtitles')
                ->description('Only needed when the platform serves subtitles as separate links.')
                ->collapsed()
                ->schema([
                    KeyValue::make('subs')
                        ->keyLabel('Language code (ar, en, tr …)')
                        ->valueLabel('Subtitle file URL')
                        ->addActionLabel('Add subtitle')
                        ->columnSpanFull(),
                ]),

            Section::make('Processing')
                ->columns(3)
                ->schema([
                    Select::make('mode')
                        ->options([
                            'soft' => 'soft — selectable tracks',
                            'hard' => 'hard — burned in',
                            'both' => 'both files',
                            'auto' => 'auto — decide for me',
                        ])
                        ->default('soft')
                        ->required(),

                    TextInput::make('langs')
                        ->label('Languages')
                        ->default('ar.*,en.*'),

                    TextInput::make('dual')
                        ->label('Merged pair')
                        ->placeholder('ar+en')
                        ->regex('/^[a-z]{2,3}\+[a-z]{2,3}(,[a-z]{2,3}\+[a-z]{2,3})*$/')
                        ->helperText('Adds a track showing both languages.'),

                    Select::make('max_height')
                        ->label('Resolution cap')
                        ->options([720 => '720p', 1080 => '1080p', 1440 => '1440p', 2160 => '2160p'])
                        ->placeholder('best available'),

                    TextInput::make('sub_offset')
                        ->label('Subtitle offset (s)')
                        ->numeric()
                        ->minValue(-3600)
                        ->maxValue(3600)
                        ->default(0)
                        ->helperText('Negative pulls subtitles earlier.'),

                    Group::make([
                        Toggle::make('hw')
                            ->label('Hardware encoding')
                            ->default(true)
                            ->helperText('Burns several times faster; keeps the CPU free.'),

                        Toggle::make('clean_subs')
                            ->label('Clean subtitles'),
                    ]),
                ]),
        ]);
    }

    public static function table(Table $table): Table
    {
        $colors = [
            VideoJob::STATUS_PENDING    => 'gray',
            VideoJob::STATUS_PROCESSING => 'warning',
            VideoJob::STATUS_DONE       => 'success',
            VideoJob::STATUS_FAILED     => 'danger',
        ];
        $icons = [
            VideoJob::STATUS_PENDING    => Heroicon::OutlinedClock,
            VideoJob::STATUS_PROCESSING => Heroicon::OutlinedArrowPath,
            VideoJob::STATUS_DONE       => Heroicon::OutlinedCheckCircle,
            VideoJob::STATUS_FAILED     => Heroicon::OutlinedXCircle,
        ];

        return $table
            ->poll('5s')
            ->defaultSort('created_at', 'desc')
            ->columns([
                TextColumn::make('title')
                    ->label('Name')
                    ->default('(video title)')   // not placeholder(): that hides the URL line
                    ->description(fn (VideoJob $r) => str($r->url)->limit(60))
                    ->searchable()
                    ->wrap(),

                TextColumn::make('status')
                    ->badge()
                    ->color(fn (string $state) => $colors[$state] ?? 'gray')
                    ->icon(fn (string $state) => $icons[$state] ?? null),

                TextColumn::make('mode')->badge()->toggleable(),

                TextColumn::make('tracks')
                    ->label('Subtitle tracks')
                    ->formatStateUsing(fn ($state) => is_array($state) ? implode(', ', $state) : (string) $state)
                    ->placeholder('—')
                    ->toggleable(),

                TextColumn::make('size_mb')
                    ->label('Size')
                    ->formatStateUsing(fn ($state) => $state ? number_format($state, 1) . ' MB' : '—')
                    ->sortable(),

                TextColumn::make('duration_seconds')
                    ->label('Took')
                    ->formatStateUsing(fn ($state) => $state ? gmdate($state >= 3600 ? 'G:i:s' : 'i:s', (int) $state) : '—')
                    ->toggleable(),

                TextColumn::make('created_at')
                    ->dateTime('M j, H:i')
                    ->sortable()
                    ->toggleable(isToggledHiddenByDefault: true),
            ])
            ->filters([
                SelectFilter::make('status')->options([
                    VideoJob::STATUS_PENDING    => 'Pending',
                    VideoJob::STATUS_PROCESSING => 'Processing',
                    VideoJob::STATUS_DONE       => 'Done',
                    VideoJob::STATUS_FAILED     => 'Failed',
                ]),
                SelectFilter::make('mode')->options([
                    'soft' => 'soft', 'hard' => 'hard', 'both' => 'both', 'auto' => 'auto',
                ]),
            ])
            ->recordActions([
                Action::make('queue')
                    ->label('Queue')
                    ->icon(Heroicon::OutlinedPlay)
                    ->color('success')
                    ->visible(fn (VideoJob $r) => in_array($r->status, [
                        VideoJob::STATUS_PENDING, VideoJob::STATUS_FAILED,
                    ], true))
                    ->action(function (VideoJob $record) {
                        static::queue($record);
                        Notification::make()->title('Queued for processing')->success()->send();
                    }),

                Action::make('error')
                    ->label(fn (VideoJob $r) => $r->status === VideoJob::STATUS_FAILED ? 'Error' : 'Warning')
                    ->icon(Heroicon::OutlinedExclamationTriangle)
                    ->color(fn (VideoJob $r) => $r->status === VideoJob::STATUS_FAILED ? 'danger' : 'warning')
                    ->visible(fn (VideoJob $r) => filled($r->error)
                        && in_array($r->status, [VideoJob::STATUS_FAILED, VideoJob::STATUS_DONE], true))
                    ->modalHeading('Details')
                    ->modalContent(fn (VideoJob $r) => view('filament.video-job-error', ['job' => $r]))
                    ->modalSubmitAction(false),

                EditAction::make(),
                DeleteAction::make(),
            ])
            ->toolbarActions([
                BulkActionGroup::make([
                    BulkAction::make('queueAll')
                        ->label('Queue selected')
                        ->icon(Heroicon::OutlinedPlay)
                        ->color('success')
                        ->deselectRecordsAfterCompletion()
                        ->action(function (Collection $records) {
                            $queued = $records->filter(fn (VideoJob $r) => $r->status !== VideoJob::STATUS_PROCESSING)
                                ->each(fn (VideoJob $r) => static::queue($r));
                            Notification::make()
                                ->title($queued->count() . ' job(s) queued')
                                ->success()
                                ->send();
                        }),

                    DeleteBulkAction::make(),
                ]),
            ])
            ->emptyStateHeading('No downloads yet')
            ->emptyStateDescription('Add a video URL to get started.');
    }

    /** Mark pending (so the table shows it) and hand it to the queue. */
    public static function queue(VideoJob $record): void
    {
        $record->forceFill(['status' => VideoJob::STATUS_PENDING, 'error' => null])->save();
        ProcessVideoJob::dispatch($record);
    }

    public static function getPages(): array
    {
        return [
            'index'  => Pages\ListVideoJobs::route('/'),
            'create' => Pages\CreateVideoJob::route('/create'),
            'edit'   => Pages\EditVideoJob::route('/{record}/edit'),
        ];
    }
}
