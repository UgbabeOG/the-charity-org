import utils.net
import utils.clients
import utils.http_session
import utils.transport
import utils.session
import os
import re
import urllib.parse
import mimetypes

ROOT_DIR = r"c:\Program Files\wget\adfinternational.org"
DOMAIN = "adfinternational.org"

LINK_RE = re.compile(r'\b(href|src)=(["\'])(.*?)\2', re.IGNORECASE)

def get_local_path(url, current_dir):
    # Parse URL
    parsed = urllib.parse.urlparse(url)
    
    # We only care about the path + query relative to root
    # If it's absolute, we stripped domain before calling this function usually, 
    # but let's handle just the path part here.
    
    path = parsed.path
    query = parsed.query
    
    if not path:
        path = "/"

    # Remove leading slash for local file checks
    if path.startswith('/'):
        clean_path = path[1:]
    else:
        clean_path = path

    # Base candidates
    candidates = []
    
    # 1. Exact match of path
    candidates.append(clean_path)
    
    # 2. Path + index.html (for directories)
    candidates.append(os.path.join(clean_path, "index.html"))
    
    # 3. Wget handling of query strings
    if query:
        # replace ? with @
        query_part = query
        # Wget typically escapes some chars in query, but mostly it's ? -> @
        # and simple characters stay.
        
        # Candidate: path@query
        # Note: path includes the filename like style.css
        # So style.css@ver=1
        wget_name = f"{clean_path}@{query_part}"
        candidates.append(wget_name)
        
        # 4. Wget often appends the extension AGAIN if it's not .html
        # e.g. style.css?ver=1 -> style.css@ver=1.css
        # derived from the path's extension
        root, ext = os.path.splitext(clean_path)
        if ext:
            candidates.append(wget_name + ext)
        else:
             # If no extension, maybe it added .html?
             candidates.append(wget_name + ".html")

    # 5. Just .html appended (for /local/path -> /local/path.html)
    candidates.append(clean_path + ".html")
    
    # Check all candidates
    for cand in candidates:
        abs_target = os.path.join(ROOT_DIR, cand)
        if os.path.exists(abs_target):
            try:
                rel_path = os.path.relpath(abs_target, current_dir)
                return rel_path.replace(os.sep, '/')
            except ValueError:
                pass
            
    return None

def process_file(file_path):
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    def replacer(match):
        attr = match.group(1)
        quote = match.group(2)
        url = match.group(3)

        if url.startswith(('#', 'javascript:', 'mailto:', 'tel:', 'data:')):
            return match.group(0)

        parsed = urllib.parse.urlparse(url)
        
        # Check domain
        if parsed.netloc:
            # If it has a domain, it must be ours
            is_our_domain = parsed.netloc == DOMAIN or parsed.netloc == 'www.' + DOMAIN
            if not is_our_domain:
                return match.group(0) # External link
        else:
            # No domain = relative path. Check if it's root relative or valid relative
            # If valid relative to file, it might already be correct, or we need to ensure it maps to a file.
            pass

        # Reconstruct path+query to pass to resolver
        # If it was absolute, we just want the path part now
        full_path = parsed.path
        if parsed.query:
             full_path += '?' + parsed.query
        
        # If it was empty path (just domain), it's /
        if not full_path and parsed.netloc:
             full_path = "/"
             
        if not full_path:
             return match.group(0)

        current_dir = os.path.dirname(file_path)
        new_rel_path = get_local_path(full_path, current_dir)

        if new_rel_path:
            return f'{attr}={quote}{new_rel_path}{quote}'
        else:
            # If we couldn't find a file, but it was an absolute link to our domain,
            # we should probably convert it to a relative link anyway if we can guess it,
            # BUT breaking it is bad.
            # If it's absolute (https://...), users want it rewritten to local.
            # If we can't find the file, we can't be sure where it is.
            # However, we can try a "best guess" relative path used by wget?
            # Or just leave it. 
            # Given the user request "rewrite the links... to point to my local copies",
            # if the local copy is missing, maybe pointing to the online one is better than a broken dead link?
            # Or maybe they want it relative regardless?
            # I will leave it alone if I can't find the target.
            return match.group(0)

    new_content = LINK_RE.sub(replacer, content)

    if new_content != content:
        # print(f"Rewrote {file_path}") # Noise reduction
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(new_content)

def main():
    count = 0
    # Walk again
    for root, dirs, files in os.walk(ROOT_DIR):
        for name in files:
            if name.endswith('.html'):
                # Also process files that look like html but might have other names? 
                # Wget saves some as .html.
                full_path = os.path.join(root, name)
                process_file(full_path)
                count += 1
                if count % 100 == 0:
                    print(f"Processed {count} files...")
    print(f"Finished processing {count} files.")

if __name__ == "__main__":
    main()
