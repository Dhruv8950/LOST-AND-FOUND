// ---------- Location dropdown filter (index page) ----------
function applyLocationFilter(location) {
    const url = new URL(window.location.href);
    if (location) {
        url.searchParams.set("location", location);
    } else {
        url.searchParams.delete("location");
    }
    window.location.href = url.toString();
}

// ---------- Image preview on post form ----------
document.addEventListener("DOMContentLoaded", function () {
    const imageInput = document.getElementById("image");
    const previewDiv = document.getElementById("imagePreview");

    if (imageInput && previewDiv) {
        imageInput.addEventListener("change", function () {
            previewDiv.innerHTML = "";
            if (this.files && this.files[0]) {
                const reader = new FileReader();
                reader.onload = function (e) {
                    const img = document.createElement("img");
                    img.src = e.target.result;
                    img.alt = "Preview";
                    previewDiv.appendChild(img);
                };
                reader.readAsDataURL(this.files[0]);
            }
        });
    }
});
