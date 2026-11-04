<?php
// Added to the STACK-API image by stack-agents-michele (stack-api/Dockerfile;
// PROJECT_LOG.md, 2026-11-02). Not part of STACK.
//
// Keeps each question's compiled form between requests, as Moodle keeps it in its
// database (qtype_stack_options.compiledcache, filled by question.php's get_cached()).
// The STACK-API has no database, so it compiled the whole question again on every
// /render, /validate, /grade and /test: for a 99 KB question, 3.6-3.9 s of a 3.75 s
// render, against 0.13 s of Maxima (measured 2026-11-02).
//
// The key is the question's XML, its <deployedseed> lines left out (the compiled form
// doesn't depend on them, and our preview forces one per variant), and STACK's version.
// Any change to the question is another key, so a stale form is never used. A question
// that fails to compile is not kept: its error is found again on every call, as before.
// The form is stored as JSON, exactly as Moodle stores it.

namespace api\util;

class StackCompiledCache {
    // One JSON file per question, inside the container (gone when the container is recreated).
    const FOLDER = '/tmp/stack-compiled';
    // The most questions kept; past that, the least recently used go first.
    const KEPT = 2000;

    /**
     * Give the question its compiled form when it was kept; otherwise keep the form
     * this request compiles (STACK compiles when it first needs to, later in the request).
     */
    public static function attach(\qtype_stack_question $question, $xml): void {
        if (!is_string($xml)) {
            return;
        }
        $file = self::FOLDER . '/' . self::key($xml) . '.json';
        $kept = @file_get_contents($file);
        if ($kept !== false) {
            $compiled = json_decode($kept, true);
            if (is_array($compiled) && $compiled && !isset($compiled['FAIL'])) {
                $question->compiledcache = $compiled;
                @touch($file);   // recently used: pruned last
                return;
            }
        }
        register_shutdown_function(function () use ($question, $file) {
            self::keep($question->compiledcache, $file);
        });
    }

    /** The file name for a question: its XML without deployed seeds, and STACK's version. */
    private static function key(string $xml): string {
        $withoutseeds = preg_replace('~<deployedseed>\s*-?\d+\s*</deployedseed>~i', '', $xml);
        return hash('sha256', get_config('qtype_stack', 'version') . "\n" . $withoutseeds);
    }

    /** Write a complete, successful compiled form; never a failed or empty one. */
    private static function keep($compiled, string $file): void {
        if (!is_array($compiled) || !$compiled || isset($compiled['FAIL'])) {
            return;
        }
        $json = json_encode($compiled);
        if ($json === false) {
            return;
        }
        @mkdir(self::FOLDER, 0700, true);
        // Written aside, then moved in place: another request never reads half a file.
        $partial = $file . '.' . getmypid() . '.part';
        if (@file_put_contents($partial, $json) === false || !@rename($partial, $file)) {
            @unlink($partial);
            return;
        }
        self::prune();
    }

    /** Past KEPT questions, delete the least recently used down to 90% of it. */
    private static function prune(): void {
        $files = glob(self::FOLDER . '/*.json') ?: [];
        if (count($files) <= self::KEPT) {
            return;
        }
        $used = [];
        foreach ($files as $name) {
            $used[$name] = @filemtime($name) ?: 0;
        }
        asort($used);
        foreach (array_slice(array_keys($used), 0, count($files) - (int) (self::KEPT * 0.9)) as $name) {
            @unlink($name);
        }
    }
}
