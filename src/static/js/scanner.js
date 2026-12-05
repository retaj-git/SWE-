// TODO (Shrouk - FR-09):
document.addEventListener("DOMContentLoaded", function () {

    const resultDiv = document.getElementById("scan-result");
    const scanAgainButton = document.getElementById("scan-again");

    let scanner = null;
    let isProcessing = false;

    function startScanner() {

        scanner = new Html5QrcodeScanner(
            "reader",
            {
                fps: 10,
                qrbox: {
                    width: 250,
                    height: 250
                }
            },
            false
        );

        scanner.render(onScanSuccess);
    }

    async function onScanSuccess(decodedText) {

        if (isProcessing) {
            return;
        }

        isProcessing = true;

        try {

            await scanner.clear();

            resultDiv.innerHTML = `
                <div class="alert alert-info">
                    Verifying ticket...
                </div>
            `;

            const response = await fetch("/api/scan-ticket", {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    qr_payload: decodedText
                })
            });

            const data = await response.json();

            if (data.success) {

                resultDiv.innerHTML = `
                    <div class="alert alert-success">
                        <strong>Success!</strong><br>
                        ${data.message}<br>
                        Event: ${data.event}
                    </div>
                `;

            } else {

                resultDiv.innerHTML = `
                    <div class="alert alert-danger">
                        <strong>Failed!</strong><br>
                        ${data.message}
                    </div>
                `;

            }

        } catch (error) {

            resultDiv.innerHTML = `
                <div class="alert alert-danger">
                    An error occurred. Please try again.
                </div>
            `;

        }

        scanAgainButton.style.display = "inline-block";
    }

    scanAgainButton.addEventListener("click", function () {

        resultDiv.innerHTML = "";

        scanAgainButton.style.display = "none";

        isProcessing = false;

        startScanner();

    });

    startScanner();

});
