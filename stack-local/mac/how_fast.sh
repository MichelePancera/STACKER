#!/bin/bash
# Where the time of a question goes on a Mac: Maxima's start, and STACK's own work. Run by .github/workflows/stack-on-mac.yml.
#   bash how_fast.sh stack-mac.tar.gz QUESTIONS_FOLDER
root=/Users/Shared/STACKER/stack
mkdir -p "$(dirname "$root")" && tar xzf "$1" -C "$(dirname "$root")"
echo "$(sysctl -n hw.ncpu) processors, $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.memsize | awk '{print $1/2^30}') GB"
start() { printf 'quit();\n' | "$root/data/stack/maxima-optimised" > /dev/null; }
echo "20 starts of a program that does nothing:"; time for i in $(seq 20); do /usr/bin/true; done
echo "Maxima's first start:"; time start
echo "20 more, one after the other:"; time for i in $(seq 20); do start; done
echo "20 more, four at a time:"; time (for i in $(seq 5); do start & start & start & start & wait; done)
"$root/bin/stack-start" & ours=$!
sleep 2
question=$(find "$2" -name AlgMap-3-8.xml | head -1)
"$root/bin/php" -n -r 'echo json_encode(["questionDefinition"=>file_get_contents($argv[1])]);' "$question" > /tmp/how_fast.json
for route in render render render test test test; do
  curl -s -o /dev/null -w "$route: %{time_total} s\n" -H "Content-Type: application/json" --data @/tmp/how_fast.json "http://127.0.0.1:3190/$route"
done
# The same check once more, keeping what STACK asks of Maxima: how many times, and how long Maxima alone takes over it.
image=$root/data/stack/maxima-optimised; asked=$(mktemp -d)
mv "$image" "$image.real"
printf '#!/bin/bash\nf=$(mktemp "%s/XXXXXX"); sed "/^quit();/q" > "$f"; exec "%s.real" < "$f"\n' "$asked" "$image" > "$image"; chmod +x "$image"
curl -s -o /dev/null -H "Content-Type: application/json" --data @/tmp/how_fast.json "http://127.0.0.1:3190/test"
echo "One check asks Maxima $(ls "$asked" | wc -l) times. All of them again, without PHP:"
time for f in "$asked"/*; do "$image.real" < "$f" > /dev/null 2>&1; done
kill "$ours"; sleep 3
rm -rf "$(dirname "$root")"
