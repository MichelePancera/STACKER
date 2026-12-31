<?php
// What PHP's own small web server answers, as Apache does with STACK's api/public/.htaccess: a file that is there is handed
// over, anything else is index.php's. Pictures (plot.php/NAME) and widgets (cors.php) are programs of their own: without
// this, index.php answered for them too, and a question had its words but no pictures (2026-12-31).
$public = __DIR__ . '/stack/api/public';
$path = urldecode(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?: '/');
$program = explode('/', ltrim($path, '/'))[0];
chdir($public);
if ($program === 'plot.php' || $program === 'cors.php') {
    require("$public/$program");
    return true;
}
if (strpos($path, '..') === false && $path !== '/' && is_file($public . $path)) {
    return false;
}
require("$public/index.php");
