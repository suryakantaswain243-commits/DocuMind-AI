
// ==========================================
// DOCUMIND AI — PROFESSIONAL DASHBOARD
// ==========================================

// ------------------------------------------
// DOM ELEMENTS
// ------------------------------------------

const $ = (id) => document.getElementById(id);

const fileInput = $("fileInput");
const documentList = $("documentList");
const searchInput = $("searchInput");
const typeFilter = $("typeFilter");
const uploadMessage = $("uploadMessage");
const dropArea = $("dropArea");

const semanticSearchInput = $("semanticSearchInput");
const semanticSearchBtn = $("semanticSearchBtn");
const semanticSearchDocumentSelect = $("semanticSearchDocumentSelect");
const semanticSearchFilenameFilter = $("semanticSearchFilenameFilter");
const semanticSearchFileType = $("semanticSearchFileType");
const semanticSearchSort = $("semanticSearchSort");
const semanticSearchTopK = $("semanticSearchTopK");
const semanticSearchClearFilters = $("semanticSearchClearFilters");
const semanticSearchMessage = $("semanticSearchMessage");
const semanticSearchResults = $("semanticSearchResults");

const summaryDocumentSelect = $("summaryDocumentSelect");
const summarySourceLanguage = $("summarySourceLanguage");
const summaryLanguage = $("summaryLanguage");
const summaryStyle = $("summaryStyle");
const generateSummaryBtn = $("generateSummaryBtn");
const summaryMessage = $("summaryMessage");
const summaryResult = $("summaryResult");

const processingDocumentList = $("processingDocumentList");
const processingSearchInput = $("processingSearchInput");
const processingTypeFilter = $("processingTypeFilter");
const procProcessedCount = $("procProcessedCount");
const procTotalPages = $("procTotalPages");
const procCategoryCount = $("procCategoryCount");
const procStorageIndexed = $("procStorageIndexed");
const procHistoryCount = $("procHistoryCount");

const chatForm = $("chatForm");
const chatDocumentSelect = $("chatDocumentSelect");
const chatSourceStatus = $("chatSourceStatus");
const chatSourceStatusText = $("chatSourceStatusText");
const chatMessages = $("chatMessages");
const chatQuestionInput = $("chatQuestionInput");
const sendChatBtn = $("sendChatBtn");
const newChatBtn = $("newChatBtn");
const chatConversationList = $("chatConversationList");
const chatMessageStatus = $("chatMessageStatus");
const chatEmptyState = $("chatEmptyState");
const clearConversationsBtn = $("clearConversationsBtn");

// ------------------------------------------
// CONFIGURATION
// ------------------------------------------

const AUTH_URL =
    "https://ep-holy-union-bizls9z8.neonauth.c-5.ap-southeast-1.aws.neon.tech/neondb/auth";

const API_BASE = "/api";
const MAX_FILE_SIZE = 10 * 1024 * 1024;

let documents = [];
let conversations = [];
let activeConversationId = null;
let isChatLoading = false;


// ------------------------------------------
// INITIAL SETUP
// ------------------------------------------

if ($("year")) {
    $("year").textContent = new Date().getFullYear();
}

const savedName = localStorage.getItem("userName");

if (savedName) {
    if ($("userName")) $("userName").textContent = savedName;

    if ($("userAvatar")) {
        $("userAvatar").textContent =
            savedName.charAt(0).toUpperCase();
    }
}


// ------------------------------------------
// AUTHENTICATION
// ------------------------------------------

async function getAuthToken() {
    const response = await fetch(`${AUTH_URL}/get-session`, {
        method: "GET",
        credentials: "include"
    });

    if (!response.ok) {
        localStorage.removeItem("userName");
        window.location.replace("login.html");
        throw new Error(
            "Login session expired. Redirecting to login..."
        );
    }

    const token = response.headers.get("set-auth-jwt");

    if (!token) {
        localStorage.removeItem("userName");
        window.location.replace("login.html");
        throw new Error(
            "Authentication token not found. Redirecting to login..."
        );
    }

    return token;
}


async function authenticatedFetch(url, options = {}) {
    const token = await getAuthToken();

    const headers = {
        ...(options.headers || {}),
        Authorization: `Bearer ${token}`
    };

    return fetch(url, {
        ...options,
        headers
    });
}


async function getResponseData(response) {
    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            data.detail ||
            data.message ||
            "Something went wrong."
        );
    }

    return data;
}


// ------------------------------------------
// UTILITY FUNCTIONS
// ------------------------------------------

function formatSize(bytes = 0) {
    bytes = Number(bytes) || 0;

    if (bytes < 1024) return `${bytes} B`;

    if (bytes < 1024 * 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }

    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}


function getFileType(filename = "") {
    const extension = filename.split(".").pop().toLowerCase();

    if (extension === "pdf") return "PDF";
    if (extension === "docx") return "DOCX";
    if (extension === "txt") return "TXT";

    return "IMAGE";
}


function showMessage(element, message, type = "") {
    if (!element) return;

    element.textContent = message;
    element.className = type
        ? `workspace-message ${type}`
        : "workspace-message";
}


function createElement(tag, className, text) {
    const element = document.createElement(tag);

    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;

    return element;
}


// ==========================================
// SIDEBAR
// ==========================================

if ($("menuToggle")) {
    $("menuToggle").addEventListener("click", () => {
        $("sidebar")?.classList.toggle("open");
    });
}


// ==========================================
// DOCUMENT MANAGEMENT
// ==========================================


// ------------------------------------------
// LOAD DOCUMENTS
// ------------------------------------------

async function loadDocuments() {
    try {
        const response = await authenticatedFetch(
            `${API_BASE}/documents/`
        );

        const data = await getResponseData(response);

        documents = data.documents || [];

        renderDocuments();
        renderSummarySelector();
        renderSearchDocumentSelector();
        renderChatDocumentSelector();
        renderProcessingWorkspace();

    } catch (error) {
        showMessage(uploadMessage, error.message, "error");
    }
}   

// ------------------------------------------
// INITIALIZE USER PROFILE
// ------------------------------------------

async function initializeUserProfile() {
    const response = await authenticatedFetch(
        `${API_BASE}/profile`
    );

    const data = await getResponseData(response);

    const profile = data.profile;

    if (profile?.display_name) {
        localStorage.setItem("userName", profile.display_name);

        if ($("userName")) {
            $("userName").textContent = profile.display_name;
        }

        if ($("userAvatar")) {
            $("userAvatar").textContent =
                profile.display_name.charAt(0).toUpperCase();
        }
    }

    return profile;
}



// ------------------------------------------
// DOCUMENT STATISTICS
// ------------------------------------------

function renderStatistics() {
    if ($("totalDocuments")) {
        $("totalDocuments").textContent = documents.length;
    }

    if ($("processedDocuments")) {
        $("processedDocuments").textContent =
            documents.filter(doc =>
                doc.status === "processed" || doc.status === "uploaded"
            ).length;
    }

    if ($("summaryCount")) {
        $("summaryCount").textContent =
            documents.filter(doc => doc.summary).length;
    }

    const totalBytes = documents.reduce(
        (sum, doc) => sum + (Number(doc.file_size) || 0),
        0
    );

    if ($("storageUsed")) {
        $("storageUsed").textContent = formatSize(totalBytes);
    }

    if ($("documentCount")) {
        $("documentCount").textContent =
            `${documents.length} files`;
    }
}


// ------------------------------------------
// RENDER DOCUMENT LIBRARY
// ------------------------------------------

function renderDocuments() {
    if (!documentList) return;

    const searchTerm =
        (searchInput?.value || "").toLowerCase();

    const selectedType =
        typeFilter?.value || "all";

    const filtered = documents.filter(doc => {
        const filename = (doc.filename || "").toLowerCase();

        const matchesSearch = filename.includes(searchTerm);

        const extension = filename.split(".").pop();

        const matchesType =
            selectedType === "all" ||
            (
                selectedType === "image"
                    ? ["png", "jpg", "jpeg"].includes(extension)
                    : extension === selectedType
            );

        return matchesSearch && matchesType;
    });

    renderStatistics();

    documentList.innerHTML = "";

    if (filtered.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 5;
        cell.className = "empty-state";

        const title = createElement(
            "strong",
            "",
            documents.length
                ? "No matching documents"
                : "No documents uploaded yet."
        );

        const description = createElement(
            "p",
            "",
            documents.length
                ? "Try changing your search or file type."
                : "Upload your first document to get started."
        );

        cell.append(title, description);
        row.appendChild(cell);
        documentList.appendChild(row);

        return;
    }

    filtered.forEach(doc => {
        const row = document.createElement("tr");

        const nameCell = document.createElement("td");
        const nameContainer = createElement("div", "file-name");

        const icon = createElement(
            "span",
            "file-icon",
            getFileType(doc.filename)
        );

        const name = createElement(
            "span",
            "",
            doc.filename || "Untitled document"
        );

        nameContainer.append(icon, name);
        nameCell.appendChild(nameContainer);

        const typeCell = createElement(
            "td",
            "",
            getFileType(doc.filename)
        );

        const sizeCell = createElement(
            "td",
            "",
            formatSize(doc.file_size)
        );

        const statusCell = document.createElement("td");

        const status = createElement(
            "span",
            "status",
            doc.status || "Unknown"
        );

        statusCell.appendChild(status);

        const actionCell = document.createElement("td");

        const downloadButton = createElement(
            "button",
            "action-button",
            "Download"
        );

        downloadButton.type = "button";
        downloadButton.addEventListener("click", () => {
            viewDocument(doc.id);
        });

        const deleteButton = createElement(
            "button",
            "action-button delete-button",
            "Delete"
        );

        deleteButton.type = "button";
        deleteButton.addEventListener("click", () => {
            deleteDocument(doc.id);
        });

        actionCell.append(downloadButton, deleteButton);

        row.append(
            nameCell,
            typeCell,
            sizeCell,
            statusCell,
            actionCell
        );

        documentList.appendChild(row);
    });
}


// ------------------------------------------
// DOCUMENT UPLOAD
// ------------------------------------------

if (fileInput) {
    fileInput.addEventListener("change", event => {
        uploadFiles(event.target.files);
    });
}


async function uploadFiles(files) {
    const selectedFiles = Array.from(files || []);

    if (!selectedFiles.length) return;

    const allowedExtensions = [
        "pdf", "docx", "txt", "png", "jpg", "jpeg"
    ];

    let successful = 0;
    let failed = 0;

    try {
        const token = await getAuthToken();

        for (const file of selectedFiles) {
            const extension = file.name
                .split(".")
                .pop()
                .toLowerCase();

            if (!allowedExtensions.includes(extension)) {
                failed++;

                showMessage(
                    uploadMessage,
                    `${file.name}: Unsupported file type.`,
                    "error"
                );

                continue;
            }

            if (file.size > MAX_FILE_SIZE) {
                failed++;

                showMessage(
                    uploadMessage,
                    `${file.name} exceeds the 10 MB limit.`,
                    "error"
                );

                continue;
            }

            showMessage(
                uploadMessage,
                `Uploading ${file.name}... Please wait.`
            );

            const formData = new FormData();
            formData.append("file", file);

            try {
                const response = await fetch(
                    `${API_BASE}/documents/upload`,
                    {
                        method: "POST",
                        headers: {
                            Authorization: `Bearer ${token}`
                        },
                        body: formData
                    }
                );

                await getResponseData(response);
                successful++;

            } catch (error) {
                failed++;

                showMessage(
                    uploadMessage,
                    `${file.name}: ${error.message}`,
                    "error"
                );
            }
        }

        await loadDocuments();

        if (successful > 0) {
            showMessage(
                uploadMessage,
                `${successful} document(s) uploaded successfully.` +
                (failed ? ` ${failed} file(s) failed.` : ""),
                "success"
            );
        } else {
            showMessage(
                uploadMessage,
                `No files uploaded successfully. ${failed} file(s) failed.`,
                "error"
            );
        }

    } catch (error) {
        showMessage(uploadMessage, error.message, "error");

    } finally {
        if (fileInput) fileInput.value = "";
    }
}


// ------------------------------------------
// DOWNLOAD DOCUMENT
// ------------------------------------------


async function viewDocument(documentId) {
    try {
        const response = await authenticatedFetch(
            `${API_BASE}/documents/${documentId}/download?format=json`
        );

        const data = await getResponseData(response);

        if (!data.download_url) {
            throw new Error("Download link was not returned.");
        }

        const link = document.createElement("a");
        link.href = data.download_url;
        link.download = data.filename || "document";
        link.rel = "noopener";
        link.style.display = "none";

        document.body.appendChild(link);
        link.click();
        link.remove();

    } catch (error) {
        showMessage(uploadMessage, error.message, "error");
    }
}



// ------------------------------------------
// DELETE DOCUMENT
// ------------------------------------------


async function deleteDocument(documentId) {
    try {
        const response = await authenticatedFetch(
            `${API_BASE}/documents/${documentId}`,
            { method: "DELETE" }
        );

        await getResponseData(response);

        showMessage(
            uploadMessage,
            "Document deleted successfully.",
            "success"
        );

        await loadDocuments();

    } catch (error) {
        showMessage(uploadMessage, error.message, "error");
    }
}



// ------------------------------------------
// DOCUMENT FILTERING
// ------------------------------------------

if (searchInput) {
    searchInput.addEventListener("input", renderDocuments);
}

if (typeFilter) {
    typeFilter.addEventListener("change", renderDocuments);
}


// ==========================================
// AI SUMMARIZER WORKSPACE
// ==========================================


// Populate the document selector using uploaded documents.


// ==========================================
// AI SUMMARIZER WORKSPACE
// ==========================================


// ------------------------------------------
// POPULATE DOCUMENT SELECTOR
// ------------------------------------------

function renderSummarySelector() {
    if (!summaryDocumentSelect) return;

    const previousValue = summaryDocumentSelect.value;

    summaryDocumentSelect.innerHTML = "";

    const defaultOption = createElement(
        "option",
        "",
        "Select a document"
    );

    defaultOption.value = "";

    summaryDocumentSelect.appendChild(defaultOption);

    documents.forEach(doc => {
        const option = createElement(
            "option",
            "",
            doc.filename || "Untitled document"
        );

        option.value = doc.id;

        summaryDocumentSelect.appendChild(option);
    });

    if (documents.some(doc => doc.id === previousValue)) {
        summaryDocumentSelect.value = previousValue;
    }
}


// ------------------------------------------
// DISPLAY SUMMARY RESULT
// ------------------------------------------

function displaySummary(summary, filename, language, style) {
    if (!summaryResult) return;

    summaryResult.innerHTML = "";

    const heading = createElement(
        "h3",
        "",
        "AI-Generated Summary"
    );

    const metadata = createElement(
        "p",
        "summary-metadata",
        `${filename} · ${language} · ${style.charAt(0).toUpperCase() + style.slice(1)}`
    );

    const content = createElement(
        "p",
        "summary-content",
        summary
    );

    summaryResult.append(
        heading,
        metadata,
        content
    );
}


// ------------------------------------------
// GENERATE AI SUMMARY
// ------------------------------------------

async function displayDocumentSummary() {

    const documentId = summaryDocumentSelect?.value;

   // Current development: English-only summarization
    const sourceLanguage = "English";
    const outputLanguage = "English";
    const style =
        summaryStyle?.value || "simple";


    // Validate document selection.

    if (!documentId) {
        showMessage(
            summaryMessage,
            "Please select a document first.",
            "error"
        );

        return;
    }


    const selectedDocument = documents.find(
        doc => doc.id === documentId
    );

    if (!selectedDocument) {
        showMessage(
            summaryMessage,
            "Document not found. Please refresh your documents.",
            "error"
        );

        return;
    }


    // Disable button while processing.

    if (generateSummaryBtn) {
        generateSummaryBtn.disabled = true;
        generateSummaryBtn.textContent = "Generating...";
    }

    if (summaryResult) {
        summaryResult.innerHTML = "";

        summaryResult.appendChild(
            createElement(
                "p",
                "",
                "Your document is being analyzed. Please wait..."
            )
        );
    }

    showMessage(
        summaryMessage,
        "AI is analyzing your document and preparing your summary..."
    );


    try {

        // Request summary from backend.

        const response = await authenticatedFetch(
            `${API_BASE}/documents/${documentId}/summary`,
            {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    source_language: sourceLanguage,
                    language: outputLanguage,
                    style: style
                })
            }
        );

        const data = await getResponseData(response);


        const summary =
            data.summary ||
            data.summary_text ||
            data.document?.summary ||
            data.document?.summary_text ||
            "";


        if (!summary) {
            throw new Error(
                "The AI service did not return a summary."
            );
        }


        // Update cached document summary and dashboard statistics immediately.
        selectedDocument.summary = summary;
        renderStatistics();

        // Display formatted result.

        displaySummary(
            summary,
            selectedDocument.filename || "Document",
            outputLanguage,
            style
        );


        showMessage(
            summaryMessage,
            data.generated === false
                ? "Existing summary loaded successfully."
                : "Your AI summary has been generated successfully.",
            "success"
        );


    } catch (error) {

        showMessage(
            summaryMessage,
            error.message,
            "error"
        );

        if (summaryResult) {
            summaryResult.innerHTML = "";

            summaryResult.appendChild(
                createElement(
                    "p",
                    "error-message",
                    error.message
                )
            );
        }

    } finally {

        if (generateSummaryBtn) {
            generateSummaryBtn.disabled = false;
            generateSummaryBtn.textContent = "✧ Generate AI Summary";
        }

    }
}


// ------------------------------------------
// GENERATE BUTTON EVENT
// ------------------------------------------

if (generateSummaryBtn) {
    generateSummaryBtn.addEventListener(
        "click",
        displayDocumentSummary
    );
}



// ==========================================
// SEMANTIC SEARCH WORKSPACE
// ==========================================

function renderSearchDocumentSelector() {
    if (!semanticSearchDocumentSelect) return;

    const previousValue = semanticSearchDocumentSelect.value;

    semanticSearchDocumentSelect.innerHTML = "";

    const allOption = createElement(
        "option",
        "",
        "All Documents"
    );
    allOption.value = "";
    semanticSearchDocumentSelect.appendChild(allOption);

    documents.forEach(doc => {
        const option = createElement(
            "option",
            "",
            doc.filename || "Untitled document"
        );
        option.value = doc.id;
        semanticSearchDocumentSelect.appendChild(option);
    });

    if (
        previousValue &&
        documents.some(doc => String(doc.id) === previousValue)
    ) {
        semanticSearchDocumentSelect.value = previousValue;
    }
}


function escapeRegExp(value = "") {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}


function appendHighlightedText(container, text, terms = []) {
    const sourceText = String(text || "");
    const cleanTerms = Array.from(
        new Set(
            (Array.isArray(terms) ? terms : [])
                .map(term => String(term || "").trim())
                .filter(term => term.length > 0)
        )
    ).sort((a, b) => b.length - a.length);

    if (!cleanTerms.length) {
        container.appendChild(document.createTextNode(sourceText));
        return;
    }

    const patternParts = cleanTerms.map(term => {
        const escaped = escapeRegExp(term);
        return /^[\x00-\x7F]+$/.test(term) ? `\\b${escaped}\\b` : escaped;
    });

    const regex = new RegExp(`(${patternParts.join("|")})`, "gi");
    const matcher = new RegExp(`^(?:${patternParts.join("|")})$`, "i");

    const parts = sourceText.split(regex);
    parts.forEach(part => {
        if (!part) return;
        if (matcher.test(part)) {
            const mark = createElement("mark", "search-highlight", part);
            container.appendChild(mark);
        } else {
            container.appendChild(document.createTextNode(part));
        }
    });
}


async function openOriginalDocument(documentId, pageNumber = null, fileType = "") {
    try {
        const response = await authenticatedFetch(
            `${API_BASE}/documents/${documentId}/download?format=json&disposition=inline`
        );

        const data = await getResponseData(response);

        if (!data.download_url) {
            throw new Error("Document link was not returned.");
        }

        const isPdf = String(fileType || "").toUpperCase() === "PDF"
            || String(data.filename || "").toLowerCase().endsWith(".pdf");

        const targetUrl = (isPdf && pageNumber && Number(pageNumber) > 0)
            ? `${data.download_url}#page=${Number(pageNumber)}`
            : data.download_url;

        window.open(targetUrl, "_blank", "noopener,noreferrer");

    } catch (error) {
        showMessage(semanticSearchMessage, error.message, "error");
    }
}


function clearSemanticSearchFilters() {
    if (semanticSearchDocumentSelect) semanticSearchDocumentSelect.value = "";
    if (semanticSearchFilenameFilter) semanticSearchFilenameFilter.value = "";
    if (semanticSearchFileType) semanticSearchFileType.value = "all";
    if (semanticSearchSort) semanticSearchSort.value = "relevance";
    if (semanticSearchTopK) semanticSearchTopK.value = "5";

    if ((semanticSearchInput?.value.trim() || "").length >= 2) {
        performSemanticSearch();
    } else {
        showMessage(semanticSearchMessage, "Filters cleared.");
    }
}


async function performSemanticSearch() {
    const query = semanticSearchInput?.value.trim() || "";
    const documentId = semanticSearchDocumentSelect?.value || null;
    const filenameFilter = semanticSearchFilenameFilter?.value.trim() || "";
    const fileType = semanticSearchFileType?.value || "all";
    const sortBy = semanticSearchSort?.value || "relevance";
    const topK = Number(semanticSearchTopK?.value) || 5;

    if (query.length < 2) {
        showMessage(
            semanticSearchMessage,
            "Please enter at least 2 characters.",
            "error"
        );

        if (semanticSearchResults) {
            semanticSearchResults.innerHTML = "";
        }

        return;
    }

    semanticSearchBtn.disabled = true;
    semanticSearchBtn.textContent = "Searching...";

    showMessage(
        semanticSearchMessage,
        "Searching your documents..."
    );

    if (semanticSearchResults) {
        semanticSearchResults.innerHTML = "";
    }

    try {
        const payload = {
            query,
            top_k: topK,
            file_type: fileType,
            sort_by: sortBy
        };

        if (documentId) {
            payload.document_id = documentId;
        }

        if (filenameFilter) {
            payload.filename_filter = filenameFilter;
        }

        const response = await authenticatedFetch(
            `${API_BASE}/search/`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(payload)
            }
        );

        const data = await getResponseData(response);

        displaySemanticResults(data.results || []);

    } catch (error) {
        showMessage(
            semanticSearchMessage,
            error.message,
            "error"
        );

    } finally {
        semanticSearchBtn.disabled = false;
        semanticSearchBtn.textContent = "Search";
    }
}


function displaySemanticResults(results) {
    if (!semanticSearchResults) return;

    semanticSearchResults.innerHTML = "";

    if (!results.length) {
        showMessage(
            semanticSearchMessage,
            "No matching document sections found. Try broader keywords or clear filters."
        );

        semanticSearchResults.appendChild(
            createElement(
                "p",
                "search-empty-note",
                "No relevant passages matched your query and selected filters."
            )
        );

        return;
    }

    showMessage(
        semanticSearchMessage,
        `${results.length} relevant result(s) found.`,
        "success"
    );

    results.forEach(result => {
        const card = createElement(
            "article",
            "search-result-card"
        );

        const header = createElement("div", "search-result-header");
        const titleGroup = createElement("div", "search-result-title-group");

        const fileTypeLabel = result.file_type || getFileType(result.filename);
        const fileBadge = createElement(
            "span",
            `search-file-badge badge-${fileTypeLabel.toLowerCase()}`,
            fileTypeLabel
        );

        const title = createElement(
            "h3",
            "",
            result.filename || "Document"
        );

        titleGroup.append(fileBadge, title);

        const pageBadge = createElement(
            "span",
            "search-page-badge",
            `Page ${result.page_number ?? "N/A"}`
        );

        header.append(titleGroup, pageBadge);

        const similarityValue = Number(result.similarity);
        const keywordCount = Number(result.keyword_score) || 0;

        const metaParts = [];
        if (Number.isFinite(similarityValue) && similarityValue > 0) {
            metaParts.push(`Semantic match: ${(similarityValue * 100).toFixed(1)}%`);
        }
        if (keywordCount > 0) {
            metaParts.push(
                `${keywordCount} keyword${keywordCount === 1 ? "" : "s"} matched`
            );
        }

        const similarity = createElement(
            "p",
            "search-result-similarity",
            metaParts.length ? metaParts.join(" · ") : "Related passage"
        );

        const content = createElement("p", "search-result-content");
        const matchedTerms = Array.isArray(result.matched_terms)
            ? result.matched_terms
            : [];
        appendHighlightedText(
            content,
            result.content || "No text available.",
            matchedTerms
        );

        card.append(header, similarity, content);

        if (matchedTerms.length > 0) {
            const termsRow = createElement("div", "search-matched-terms");
            termsRow.appendChild(
                createElement("span", "search-terms-label", "Matched terms:")
            );
            matchedTerms.forEach(term => {
                termsRow.appendChild(
                    createElement("span", "search-term-chip", term)
                );
            });
            card.appendChild(termsRow);
        }

        const actions = createElement("div", "search-result-actions");

        const openButton = createElement(
            "button",
            "action-button search-open-button",
            "Open Document ↗"
        );
        openButton.type = "button";
        openButton.addEventListener("click", () => {
            openOriginalDocument(
                result.document_id,
                result.page_number,
                fileTypeLabel
            );
        });

        const downloadButton = createElement(
            "button",
            "secondary-button search-download-button",
            "Download"
        );
        downloadButton.type = "button";
        downloadButton.addEventListener("click", () => {
            viewDocument(result.document_id);
        });

        actions.append(openButton, downloadButton);
        card.appendChild(actions);

        semanticSearchResults.appendChild(card);
    });
}


if (semanticSearchBtn) {
    semanticSearchBtn.addEventListener(
        "click",
        performSemanticSearch
    );
}

if (semanticSearchInput) {
    semanticSearchInput.addEventListener("keydown", event => {
        if (event.key === "Enter") {
            event.preventDefault();
            performSemanticSearch();
        }
    });
}

if (semanticSearchFilenameFilter) {
    semanticSearchFilenameFilter.addEventListener("keydown", event => {
        if (event.key === "Enter") {
            event.preventDefault();
            performSemanticSearch();
        }
    });
}

if (semanticSearchClearFilters) {
    semanticSearchClearFilters.addEventListener(
        "click",
        clearSemanticSearchFilters
    );
}

[
    semanticSearchDocumentSelect,
    semanticSearchFileType,
    semanticSearchSort,
    semanticSearchTopK
].forEach(control => {
    if (control) {
        control.addEventListener("change", () => {
            if ((semanticSearchInput?.value.trim() || "").length >= 2) {
                performSemanticSearch();
            }
        });
    }
});


// ==========================================
// DOCUMENT PROCESSING WORKSPACE
// ==========================================

// This workspace displays the processing information
// already available through the existing document APIs.

function formatUploadDate(isoString) {
    if (!isoString) return "";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric"
    });
}


function renderProcessingStats() {
    const processed = documents.filter(
        doc => doc.status === "processed" || doc.status === "uploaded"
    ).length;

    const totalPages = documents.reduce(
        (sum, doc) => sum + (Number(doc.page_count) || 0),
        0
    );

    const uniqueCategories = new Set(
        documents
            .map(doc => (doc.category || "").trim())
            .filter(Boolean)
    ).size;

    const totalBytes = documents.reduce(
        (sum, doc) => sum + (Number(doc.file_size) || 0),
        0
    );

    if (procProcessedCount) procProcessedCount.textContent = processed;
    if (procTotalPages) procTotalPages.textContent = totalPages;
    if (procCategoryCount) procCategoryCount.textContent = uniqueCategories;
    if (procStorageIndexed) procStorageIndexed.textContent = formatSize(totalBytes);
}


function renderProcessingWorkspace() {
    if (!processingDocumentList) return;

    renderProcessingStats();

    const searchTerm = (processingSearchInput?.value || "").trim().toLowerCase();
    const selectedType = processingTypeFilter?.value || "all";

    const filteredDocs = documents.filter(doc => {
        const filename = (doc.filename || "").toLowerCase();
        const matchesSearch = !searchTerm || filename.includes(searchTerm);
        const ext = filename.split(".").pop();
        const matchesType =
            selectedType === "all" ||
            (selectedType === "image"
                ? ["png", "jpg", "jpeg"].includes(ext)
                : ext === selectedType);
        return matchesSearch && matchesType;
    });

    if (procHistoryCount) {
        procHistoryCount.textContent =
            `${filteredDocs.length} ${filteredDocs.length === 1 ? "file" : "files"}`;
    }

    processingDocumentList.innerHTML = "";

    if (!filteredDocs.length) {
        const emptyCard = createElement("div", "processing-empty-card");
        emptyCard.append(
            createElement(
                "strong",
                "",
                documents.length
                    ? "No matching documents"
                    : "No processed documents yet"
            ),
            createElement(
                "p",
                "",
                documents.length
                    ? "Try adjusting your filename search or file type filter."
                    : "Upload a document to run text extraction, OCR, and AI indexing."
            )
        );
        processingDocumentList.appendChild(emptyCard);
        return;
    }

    filteredDocs.forEach(doc => {
        const card = createElement("article", "processing-document-card");

        const fileTypeLabel = getFileType(doc.filename);

        // Top row: badge + filename + status/category pills
        const topRow = createElement("div", "processing-card-top");
        const titleGroup = createElement("div", "processing-card-title-group");

        const typeBadge = createElement(
            "span",
            `search-file-badge badge-${fileTypeLabel.toLowerCase()}`,
            fileTypeLabel
        );

        const nameWrap = document.createElement("div");
        nameWrap.appendChild(
            createElement("h3", "", doc.filename || "Untitled document")
        );

        const formattedDate = formatUploadDate(doc.created_at);
        if (formattedDate) {
            nameWrap.appendChild(
                createElement("span", "processing-card-date", `Uploaded ${formattedDate}`)
            );
        }

        titleGroup.append(typeBadge, nameWrap);

        const badgesWrap = createElement("div", "processing-card-badges");
        const statusValue = String(doc.status || "processed").toLowerCase();
        const statusLabel = statusValue === "uploaded"
            ? "Processed"
            : statusValue.charAt(0).toUpperCase() + statusValue.slice(1);

        const statusPill = createElement(
            "span",
            `processing-status-pill ${statusValue === "processing" ? "processing" : ""}`,
            `● ${statusLabel}`
        );

        const categoryPill = createElement(
            "span",
            "processing-category-pill",
            doc.category || "Uncategorized"
        );

        badgesWrap.append(statusPill, categoryPill);
        topRow.append(titleGroup, badgesWrap);

        // Metadata chips
        const metaRow = createElement("div", "processing-meta-chips");
        metaRow.append(
            createElement("span", "processing-meta-chip", `Size: ${formatSize(doc.file_size)}`),
            createElement("span", "processing-meta-chip", `Pages: ${doc.page_count ?? "N/A"}`),
            createElement(
                "span",
                "processing-meta-chip",
                doc.summary ? "Summary Ready" : "No Summary"
            )
        );

        // Action row
        const actionsRow = createElement("div", "processing-card-actions");

        const viewButton = createElement(
            "button",
            "action-button",
            "View Extracted Text"
        );
        viewButton.type = "button";

        const openButton = createElement(
            "button",
            "search-download-button",
            "Open Document ↗"
        );
        openButton.type = "button";
        openButton.addEventListener("click", () => {
            openOriginalDocument(doc.id, 1, fileTypeLabel);
        });

        const downloadButton = createElement(
            "button",
            "search-download-button",
            "Download"
        );
        downloadButton.type = "button";
        downloadButton.addEventListener("click", () => {
            viewDocument(doc.id);
        });

        actionsRow.append(viewButton, openButton, downloadButton);

        // Expandable extracted text drawer
        const detailsContainer = createElement("div", "processing-details");
        detailsContainer.hidden = true;

        viewButton.addEventListener("click", async () => {
            if (!detailsContainer.hidden) {
                detailsContainer.hidden = true;
                viewButton.textContent = "View Extracted Text";
                return;
            }

            viewButton.disabled = true;
            viewButton.textContent = "Loading...";

            try {
                const response = await authenticatedFetch(
                    `${API_BASE}/documents/${doc.id}`
                );

                const data = await getResponseData(response);
                const documentDetails = data.document || data;
                const rawText = documentDetails.extracted_text || "";
                const wordCount = rawText.trim()
                    ? rawText.trim().split(/\s+/).length
                    : 0;

                detailsContainer.innerHTML = "";

                const drawerHeader = createElement("div", "processing-details-header");
                drawerHeader.appendChild(
                    createElement("h4", "", "Extracted Document Content")
                );

                const toolsWrap = createElement("div", "processing-details-tools");
                toolsWrap.appendChild(
                    createElement(
                        "span",
                        "processing-details-stats",
                        `${wordCount.toLocaleString()} words · ${rawText.length.toLocaleString()} chars`
                    )
                );

                if (rawText) {
                    const copyBtn = createElement("button", "search-download-button", "Copy Text");
                    copyBtn.type = "button";
                    copyBtn.addEventListener("click", async () => {
                        try {
                            await navigator.clipboard.writeText(rawText);
                            copyBtn.textContent = "Copied!";
                            setTimeout(() => { copyBtn.textContent = "Copy Text"; }, 1600);
                        } catch {
                            copyBtn.textContent = "Copy failed";
                        }
                    });
                    toolsWrap.appendChild(copyBtn);
                }

                drawerHeader.appendChild(toolsWrap);

                const extractedText = createElement(
                    "pre",
                    "extracted-document-text",
                    rawText || "No extracted text is available."
                );

                detailsContainer.append(drawerHeader, extractedText);
                detailsContainer.hidden = false;
                viewButton.textContent = "Hide Extracted Text";

            } catch (error) {
                detailsContainer.innerHTML = "";
                detailsContainer.appendChild(
                    createElement("p", "error-message", error.message)
                );
                detailsContainer.hidden = false;
                viewButton.textContent = "Hide Extracted Text";

            } finally {
                viewButton.disabled = false;
            }
        });

        card.append(topRow, metaRow, actionsRow, detailsContainer);
        processingDocumentList.appendChild(card);
    });
}

if (processingSearchInput) {
    processingSearchInput.addEventListener("input", renderProcessingWorkspace);
}

if (processingTypeFilter) {
    processingTypeFilter.addEventListener("change", renderProcessingWorkspace);
}
// ------------------------------------------
// POPULATE CHAT DOCUMENT SELECTOR
// ------------------------------------------

function updateChatSourceStatus() {
    if (!chatSourceStatus || !chatSourceStatusText || !chatDocumentSelect) return;

    const selectedId = chatDocumentSelect.value;
    const selectedDoc = documents.find(doc => String(doc.id) === String(selectedId));

    if (selectedDoc) {
        chatSourceStatus.classList.add("ready");
        chatSourceStatusText.textContent = `Ready · ${selectedDoc.filename}`;
    } else {
        chatSourceStatus.classList.remove("ready");
        chatSourceStatusText.textContent = "Select a document";
    }
}


function renderChatDocumentSelector() {
    if (!chatDocumentSelect) return;

    const previousValue = chatDocumentSelect.value;

    chatDocumentSelect.innerHTML = "";

    const defaultOption = createElement(
        "option",
        "",
        "Select a document"
    );

    defaultOption.value = "";
    chatDocumentSelect.appendChild(defaultOption);

    documents.forEach(doc => {
        const option = createElement(
            "option",
            "",
            doc.filename || "Untitled document"
        );

        option.value = doc.id;
        chatDocumentSelect.appendChild(option);
    });

    if (
        documents.some(
            doc => String(doc.id) === previousValue
        )
    ) {
        chatDocumentSelect.value = previousValue;
    }

    updateChatSourceStatus();
}

if (chatDocumentSelect) {
    chatDocumentSelect.addEventListener("change", updateChatSourceStatus);
}

// ==========================================
// AI DOCUMENT ASSISTANT
// ==========================================


// ------------------------------------------
// CHAT EMPTY STATE
// ------------------------------------------

function resetChatMessages() {
    if (!chatMessages) return;

    chatMessages.innerHTML = "";

    if (chatEmptyState) {
        chatEmptyState.style.display = "block";
        chatMessages.appendChild(chatEmptyState);
    }
}


// ------------------------------------------
// LOAD CONVERSATIONS
// ------------------------------------------

async function loadConversations() {
    try {
        const response = await authenticatedFetch(
            `${API_BASE}/chat/conversations`
        );

        const data = await getResponseData(response);

        conversations = data.conversations || [];

        renderConversations();

    } catch (error) {
        showMessage(
            chatMessageStatus,
            error.message,
            "error"
        );
    }
}


// ------------------------------------------
// RENDER CONVERSATION HISTORY
// ------------------------------------------


function renderConversations() {
    if (!chatConversationList) return;

    chatConversationList.innerHTML = "";

    if (!conversations.length) {
        chatConversationList.appendChild(
            createElement(
                "p",
                "chat-placeholder",
                "Your conversations will appear here."
            )
        );
        return;
    }

    conversations.forEach(conversation => {
        const conversationId =
            conversation.id || conversation.conversation_id;

        const row = createElement("div", "chat-conversation-row");

        const button = createElement(
            "button",
            "chat-conversation-item",
            conversation.title || "New Conversation"
        );

        button.type = "button";

        if (String(conversationId) === String(activeConversationId)) {
            button.classList.add("active");
        }

        button.addEventListener("click", () => {
            openConversation(conversationId);
        });

        const deleteButton = createElement(
            "button",
            "chat-delete-button",
            "×"
        );

        deleteButton.type = "button";
        deleteButton.title = "Delete conversation";
        deleteButton.setAttribute("aria-label", "Delete conversation");

        deleteButton.addEventListener("click", event => {
            event.stopPropagation();
            deleteConversation(conversationId);
        });

        row.appendChild(button);
        row.appendChild(deleteButton);

        chatConversationList.appendChild(row);
    });
}


async function deleteConversation(conversationId) {
    if (!confirm("Are you sure you want to delete this conversation?")) {
        return;
    }

    try {
        const response = await authenticatedFetch(
            `${API_BASE}/chat/conversations/${conversationId}`,
            {
                method: "DELETE"
            }
        );

        await getResponseData(response);

        if (String(activeConversationId) === String(conversationId)) {
            activeConversationId = null;
            resetChatMessages();
        }

        showMessage(chatMessageStatus, "Conversation deleted successfully.");
        await loadConversations();

    } catch (error) {
        showMessage(chatMessageStatus, error.message, "error");
    }
}

async function clearAllConversations() {
    if (!conversations.length) {
        showMessage(chatMessageStatus, "There are no conversations to delete.");
        return;
    }

    if (!confirm("Delete ALL conversations? This action cannot be undone.")) {
        return;
    }

    if (clearConversationsBtn) {
        clearConversationsBtn.disabled = true;
        clearConversationsBtn.textContent = "Deleting...";
    }

    try {
        const response = await authenticatedFetch(
            `${API_BASE}/chat/conversations`,
            {
                method: "DELETE"
            }
        );

        await getResponseData(response);

        activeConversationId = null;
        conversations = [];

        resetChatMessages();
        await loadConversations();

        showMessage(chatMessageStatus, "All conversations deleted successfully.");

    } catch (error) {
        showMessage(chatMessageStatus, error.message, "error");

    } finally {
        if (clearConversationsBtn) {
            clearConversationsBtn.disabled = false;
            clearConversationsBtn.textContent = "Clear All Chats";
        }
    }
}

clearConversationsBtn?.addEventListener("click", clearAllConversations);

// ------------------------------------------
// CREATE NEW CONVERSATION
// ------------------------------------------

async function createConversation() {
    const response = await authenticatedFetch(
        `${API_BASE}/chat/conversations`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                title: "New Chat"
            })
        }
    );

    const data = await getResponseData(response);

    const conversation = data.conversation || data;

    const conversationId =
        conversation.id || conversation.conversation_id;

    if (!conversationId) {
        throw new Error(
            "Conversation was created but its ID was not returned."
        );
    }

    activeConversationId = conversationId;

    resetChatMessages();

    showMessage(chatMessageStatus, "");

    await loadConversations();

    return conversationId;
}


// ------------------------------------------
// OPEN EXISTING CONVERSATION
// ------------------------------------------

async function openConversation(conversationId) {
    if (!conversationId) return;

    showMessage(
        chatMessageStatus,
        "Loading conversation..."
    );

    try {
        const response = await authenticatedFetch(
            `${API_BASE}/chat/conversations/${conversationId}/messages`
        );

        const data = await getResponseData(response);

        activeConversationId = conversationId;

        renderChatHistory(data.messages || []);
        renderConversations();

        showMessage(chatMessageStatus, "");

    } catch (error) {
        showMessage(
            chatMessageStatus,
            error.message,
            "error"
        );
    }
}


// ------------------------------------------
// RENDER CHAT HISTORY
// ------------------------------------------

function renderChatHistory(messages) {
    resetChatMessages();

    if (!messages.length) return;

    if (chatEmptyState) {
        chatEmptyState.style.display = "none";
        chatEmptyState.remove();
    }

    messages.forEach(message => {
        addChatMessage(
            message.role,
            message.content
        );
    });
}


// ------------------------------------------
// ADD CHAT MESSAGE
// ------------------------------------------


// ==========================================
// ADD CHAT MESSAGE — FIXED
// ==========================================

function addChatMessage(role, content, sources = []) {
    if (!chatMessages) return;

    if (chatEmptyState) {
        chatEmptyState.style.display = "none";
        chatEmptyState.remove();
    }

    const messageContainer = createElement(
        "div",
        `chat-message ${role === "user" ? "user" : "assistant"}`
    );

    const label = createElement(
        "span",
        "chat-message-label",
        role === "user" ? "You" : "DocuMind AI"
    );

    const safeContent =
        typeof content === "string" && content.trim()
            ? content.trim()
            : "The AI did not generate an answer. Please check the backend AI generation logs.";

    const messageContent = createElement(
        "div",
        "chat-message-content",
        safeContent
    );

    messageContainer.append(label, messageContent);

    if (
        role !== "user" &&
        Array.isArray(sources) &&
        sources.length > 0
    ) {
        const sourceContainer = createElement(
            "div",
            "chat-sources"
        );

        const sourceTitle = createElement(
            "h4",
            "",
            "Sources cited"
        );

        const chipsWrap = createElement("div", "chat-source-chips");

        sourceContainer.append(sourceTitle, chipsWrap);

        const seenSources = new Set();

        sources.forEach(source => {
            const pageLabel = `Page ${source.page_number ?? "N/A"}`;
            const key = `${source.document_id || source.filename}:${pageLabel}`;
            if (seenSources.has(key)) return;
            seenSources.add(key);

            const chip = createElement(
                "button",
                "chat-source-chip",
                `${source.filename || "Document"} · ${pageLabel}`
            );
            chip.type = "button";
            chip.title = "Open document at this page";

            if (source.document_id) {
                chip.addEventListener("click", () => {
                    openOriginalDocument(
                        source.document_id,
                        source.page_number,
                        getFileType(source.filename)
                    );
                });
            }

            chipsWrap.appendChild(chip);
        });

        messageContainer.appendChild(sourceContainer);
    }

    chatMessages.appendChild(messageContainer);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}


// ==========================================
// SEND CHAT MESSAGE — FIXED
// ==========================================

async function sendChatMessage(question) {
    if (isChatLoading) return;

    const cleanQuestion = question.trim();
    const documentId = chatDocumentSelect?.value;

    if (!cleanQuestion) return;

    if (!documentId) {
        showMessage(
            chatMessageStatus,
            "Please select a document before asking a question.",
            "error"
        );
        return;
    }

    isChatLoading = true;

    if (sendChatBtn) {
        sendChatBtn.disabled = true;
        sendChatBtn.textContent = "Sending...";
    }

    showMessage(
        chatMessageStatus,
        "DocuMind AI is preparing your answer..."
    );

    try {
        if (!activeConversationId) {
            await createConversation();
        }

        addChatMessage("user", cleanQuestion);

        const response = await authenticatedFetch(
            `${API_BASE}/chat/conversations/${activeConversationId}/messages`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    question: cleanQuestion,
                    document_id: documentId
                })
            }
        );

        const data = await getResponseData(response);

        // IMPORTANT:
        // Never use data.message as the AI answer.
        // data.message is only the API status message.

        const answer =
            typeof data.answer === "string"
                ? data.answer.trim()
                : "";

        if (!answer) {
            console.error(
                "AI returned an empty answer. Check backend logs."
            );
        }

        addChatMessage(
            "assistant",
            answer,
            data.sources || []
        );

        if (chatQuestionInput) {
            chatQuestionInput.value = "";
            chatQuestionInput.style.height = "auto";
        }

        showMessage(chatMessageStatus, "");

        await loadConversations();

    } catch (error) {
        console.error("Chat error:", error);

        showMessage(
            chatMessageStatus,
            error.message || "Unable to generate an answer.",
            "error"
        );

    } finally {
        isChatLoading = false;

        if (sendChatBtn) {
            sendChatBtn.disabled = false;
            sendChatBtn.textContent = "Send ↑";
        }

        chatQuestionInput?.focus();
    }
}



// ------------------------------------------
// CHAT FORM
// ------------------------------------------

if (chatForm) {
    chatForm.addEventListener("submit", event => {
        event.preventDefault();

        sendChatMessage(
            chatQuestionInput?.value || ""
        );
    });
}

// Enter to send, Shift+Enter for new line, and auto-grow composer.
if (chatQuestionInput) {
    chatQuestionInput.addEventListener("keydown", event => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            sendChatMessage(chatQuestionInput.value || "");
        }
    });

    chatQuestionInput.addEventListener("input", () => {
        chatQuestionInput.style.height = "auto";
        chatQuestionInput.style.height =
            `${Math.min(chatQuestionInput.scrollHeight, 140)}px`;
    });
}

// Quick-prompt starter chips in the assistant empty state.
document.addEventListener("click", event => {
    const chip = event.target.closest(".assistant-prompt-chip");
    if (!chip || isChatLoading) return;

    const promptText = chip.dataset.prompt || "";
    if (!promptText || !chatQuestionInput) return;

    chatQuestionInput.value = promptText;
    chatQuestionInput.dispatchEvent(new Event("input"));
    chatQuestionInput.focus();

    if (chatDocumentSelect?.value) {
        sendChatMessage(promptText);
    } else {
        showMessage(
            chatMessageStatus,
            "Select a document in Knowledge Source above, then click Send.",
            "error"
        );
    }
});


// ------------------------------------------
// NEW CHAT
// ------------------------------------------

if (newChatBtn) {
    newChatBtn.addEventListener("click", async () => {
        if (isChatLoading) return;

        newChatBtn.disabled = true;
        newChatBtn.textContent = "Creating...";

        try {
            await createConversation();
            chatQuestionInput?.focus();

        } catch (error) {
            showMessage(
                chatMessageStatus,
                error.message,
                "error"
            );

        } finally {
            newChatBtn.disabled = false;
            newChatBtn.textContent = "＋ New Conversation";
        }
    });
}


// ==========================================
// DRAG AND DROP
// ==========================================

if (dropArea) {
    dropArea.addEventListener("dragover", event => {
        event.preventDefault();
        dropArea.classList.add("dragging");
    });

    dropArea.addEventListener("dragleave", () => {
        dropArea.classList.remove("dragging");
    });

    dropArea.addEventListener("drop", event => {
        event.preventDefault();

        dropArea.classList.remove("dragging");

        uploadFiles(event.dataTransfer.files);
    });
}



// ==========================================
// LOGOUT
// ==========================================

const logoutBtn = $("logoutBtn");

if (logoutBtn) {
    logoutBtn.addEventListener("click", async (event) => {
        event.preventDefault();

        if (logoutBtn.dataset.loggingOut === "true") {
            return;
        }

        logoutBtn.dataset.loggingOut = "true";

        const originalText = logoutBtn.innerHTML;
        logoutBtn.style.pointerEvents = "none";
        logoutBtn.style.opacity = "0.6";

        try {
            const response = await fetch(`${AUTH_URL}/sign-out`, {
                method: "POST",
                credentials: "include"
            });

            if (!response.ok) {
                throw new Error("Unable to sign out. Please try again.");
            }

            localStorage.removeItem("userName");

            window.location.replace("/");

        } catch (error) {
            console.error("Logout error:", error);

            alert(error.message || "Logout failed. Please try again.");

            logoutBtn.dataset.loggingOut = "false";
            logoutBtn.innerHTML = originalText;
            logoutBtn.style.pointerEvents = "";
            logoutBtn.style.opacity = "";
        }
    });
}



// ==========================================
// WORKSPACE NAVIGATION
// ==========================================

function showWorkspace(viewName, updateHistory = true) {
    const views = document.querySelectorAll("[data-view]");

    const selectedView = document.querySelector(
        `[data-view="${viewName}"]`
    );

    if (!selectedView) {
        viewName = "dashboard";
    }

    views.forEach(view => {
        view.hidden = view.dataset.view !== viewName;
    });

    const labels = {
        dashboard: "Dashboard",
        upload: "Upload Document",
        documents: "My Documents",
        summarizer: "AI Summarizer",
        "semantic-search": "Semantic Search",
        processing: "Document Processing",
        assistant: "AI Document Assistant"
    };

    if ($("currentViewLabel")) {
        $("currentViewLabel").textContent =
            labels[viewName] || "Dashboard";
    }

    document.querySelectorAll("[data-nav-link]").forEach(link => {
        link.classList.toggle(
            "active",
            link.dataset.navigate === viewName
        );
    });

    if (updateHistory) {
        window.history.pushState(
            { view: viewName },
            "",
            `#${viewName}`
        );
    }

    $("sidebar")?.classList.remove("open");

    window.scrollTo({
        top: 0,
        behavior: "smooth"
    });
}


// Navigation clicks.

document.addEventListener("click", event => {
    const navigationElement =
        event.target.closest("[data-navigate]");

    if (!navigationElement) return;

    event.preventDefault();

    showWorkspace(navigationElement.dataset.navigate);
});


// Browser Back and Forward.

window.addEventListener("popstate", () => {
    const requestedView =
        window.location.hash.substring(1) || "dashboard";

    showWorkspace(requestedView, false);
});


// ==========================================
// INITIALIZE DASHBOARD
// ==========================================


async function initializeDashboard() {
    const initialView =
        window.location.hash.substring(1) || "dashboard";

    showWorkspace(initialView, false);

    resetChatMessages();

    try {
        // First: Ensure the authenticated user has a profile.
        await initializeUserProfile();

        // Then: Load user-specific dashboard data.
        await Promise.all([
            loadDocuments(),
            loadConversations()
        ]);

    } catch (error) {
        console.error(
            "Dashboard initialization failed:",
            error
        );

        showMessage(
            uploadMessage,
            error.message,
            "error"
        );
    }
}

initializeDashboard();
