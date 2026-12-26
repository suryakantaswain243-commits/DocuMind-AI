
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

const chatForm = $("chatForm");
const chatDocumentSelect = $("chatDocumentSelect");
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
const MAX_FILE_SIZE = 20 * 1024 * 1024;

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
        throw new Error(
            "Login session expired. Please log in again."
        );
    }

    const token = response.headers.get("set-auth-jwt");

    if (!token) {
        throw new Error(
            "Authentication token not found. Please log in again."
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
            documents.filter(doc => doc.status === "uploaded").length;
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
                    `${file.name} exceeds the 20 MB limit.`,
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
            `${API_BASE}/documents/${documentId}/download`
        );

        if (!response.ok) {
            throw new Error("Unable to download document.");
        }

        // Follow the signed URL and start the download.
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);

        const documentData = documents.find(
            doc => doc.id === documentId
        );

        const link = document.createElement("a");
        link.href = url;
        link.download = documentData?.filename || "document";
        link.style.display = "none";

        document.body.appendChild(link);
        link.click();
        link.remove();

        setTimeout(() => URL.revokeObjectURL(url), 10000);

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

async function performSemanticSearch() {
    const query = semanticSearchInput?.value.trim() || "";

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
        const response = await authenticatedFetch(
            `${API_BASE}/search/`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    query,
                    top_k: 5
                })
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
            "No relevant document sections found."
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

        const title = createElement(
            "h3",
            "",
            result.filename || "Document"
        );

        const metadata = createElement(
            "p",
            "search-result-meta",
            `Page: ${result.page_number ?? "N/A"}`
        );

        const similarityValue = Number(result.similarity);

        const similarity = createElement(
            "p",
            "search-result-similarity",
            `Similarity: ${
                Number.isFinite(similarityValue)
                    ? (similarityValue * 100).toFixed(1) + "%"
                    : "N/A"
            }`
        );

        const content = createElement(
            "p",
            "search-result-content",
            result.content || "No text available."
        );

        card.append(title, metadata, similarity, content);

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


// ==========================================
// DOCUMENT PROCESSING WORKSPACE
// ==========================================

// This workspace displays the processing information
// already available through the existing document APIs.

function renderProcessingWorkspace() {
    if (!processingDocumentList) return;

    processingDocumentList.innerHTML = "";

    if (!documents.length) {
        processingDocumentList.appendChild(
            createElement(
                "p",
                "empty-state",
                "No documents are available for processing."
            )
        );

        return;
    }

    documents.forEach(doc => {
        const card = createElement(
            "article",
            "processing-document-card"
        );

        const heading = createElement(
            "h3",
            "",
            doc.filename || "Untitled document"
        );

        const details = createElement(
            "p",
            "",
            `Type: ${getFileType(doc.filename)} · ` +
            `Size: ${formatSize(doc.file_size)} · ` +
            `Pages: ${doc.page_count ?? "N/A"}`
        );

        const status = createElement(
            "p",
            "processing-status",
            `Status: ${doc.status || "Unknown"}`
        );

        const category = createElement(
            "p",
            "",
            `Category: ${doc.category || "Uncategorized"}`
        );

        const viewButton = createElement(
            "button",
            "action-button",
            "View Processing Details"
        );

        viewButton.type = "button";

        const detailsContainer = createElement(
            "div",
            "processing-details"
        );

        detailsContainer.hidden = true;

        viewButton.addEventListener("click", async () => {
            if (!detailsContainer.hidden) {
                detailsContainer.hidden = true;
                viewButton.textContent = "View Processing Details";
                return;
            }

            viewButton.disabled = true;
            viewButton.textContent = "Loading...";

            try {
                const response = await authenticatedFetch(
                    `${API_BASE}/documents/${doc.id}`
                );

                const data = await getResponseData(response);

                const documentDetails =
                    data.document || data;

                detailsContainer.innerHTML = "";

                const extractedHeading = createElement(
                    "h4",
                    "",
                    "Extracted Document Content"
                );

                const extractedText = createElement(
                    "pre",
                    "extracted-document-text",
                    documentDetails.extracted_text ||
                    "No extracted text is available."
                );

                detailsContainer.append(
                    extractedHeading,
                    extractedText
                );

                detailsContainer.hidden = false;

                viewButton.textContent = "Hide Processing Details";

            } catch (error) {
                detailsContainer.innerHTML = "";

                detailsContainer.appendChild(
                    createElement(
                        "p",
                        "error-message",
                        error.message
                    )
                );

                detailsContainer.hidden = false;
                viewButton.textContent = "Hide Processing Details";

            } finally {
                viewButton.disabled = false;
            }
        });

        card.append(
            heading,
            details,
            status,
            category,
            viewButton,
            detailsContainer
        );

        processingDocumentList.appendChild(card);
    });
}
// ------------------------------------------
// POPULATE CHAT DOCUMENT SELECTOR
// ------------------------------------------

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
            "Sources from your documents"
        );

        sourceContainer.appendChild(sourceTitle);

        sources.forEach(source => {
            const sourceText = createElement(
                "p",
                "",
                `${source.filename || "Document"} · Page ${source.page_number ?? "N/A"}`
            );

            sourceContainer.appendChild(sourceText);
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

        console.log("CHAT API RESPONSE:", data);
        console.log("AI ANSWER:", answer);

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
