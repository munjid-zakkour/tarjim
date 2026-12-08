<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('video_jobs', function (Blueprint $table) {
            $table->id();
            $table->string('title', 200)->nullable();        // output name (-n)
            $table->text('url');
            $table->string('preset', 32)->nullable();
            $table->string('mode', 8)->default('soft');       // soft | hard | both | auto
            $table->string('langs', 100)->nullable();
            $table->string('dual', 50)->nullable();           // e.g. ar+en
            $table->unsignedSmallInteger('max_height')->nullable();
            $table->float('sub_offset')->default(0);
            $table->boolean('hw')->default(true);
            $table->boolean('clean_subs')->default(false);
            $table->json('subs')->nullable();                 // {"ar": "https://…", …}
            $table->string('status', 16)->default('pending')->index();
            $table->string('tarjim_id', 64)->nullable();      // Tarjim's job id
            $table->json('files')->nullable();
            $table->json('tracks')->nullable();               // subtitle languages written
            $table->float('size_mb')->nullable();
            $table->unsignedInteger('duration_seconds')->nullable();
            $table->text('error')->nullable();                // failure, or a warning when done
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('video_jobs');
    }
};
