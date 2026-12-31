<?php
// Puts StackCompiledCache.php into the STACK-API image (run by stack-api/Dockerfile), or into
// the STACK whose folder it is given (stack-local/mac/build.sh).
// Adds two lines to STACK's question loader: load the class, and call it just before
// loadxml() hands back the question. If the loader no longer reads as expected (a new
// STACK version), the build fails here instead of running without the cache, or with
// the call in the wrong place.

$loader = ($argv[1] ?? '/srv/stack') . '/api/util/StackQuestionLoader.php';
$code = file_get_contents($loader);

$additions = [
    "require_once(__DIR__ . '/../../question.php');" =>
        "require_once(__DIR__ . '/../../question.php');\n" .
        "require_once(__DIR__ . '/StackCompiledCache.php');   // stack-agents-michele",
    "        return ['question' => \$question, 'testcases' => \$testcases];" =>
        "        StackCompiledCache::attach(\$question, \$xml);   // stack-agents-michele: compile each question once\n" .
        "        return ['question' => \$question, 'testcases' => \$testcases];",
];

foreach ($additions as $anchor => $replacement) {
    if (substr_count($code, $anchor) !== 1) {
        fwrite(STDERR, "STACK's loader has changed: can't find exactly one line\n    $anchor\n" .
            "in $loader. Check stack-api/compiled_cache/ against this STACK version.\n");
        exit(1);
    }
    $code = str_replace($anchor, $replacement, $code);
}

file_put_contents($loader, $code);
copy(__DIR__ . '/StackCompiledCache.php', dirname($loader) . '/StackCompiledCache.php');
echo "Compiled-question cache installed in $loader\n";
