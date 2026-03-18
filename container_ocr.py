import streamlit as st
import easyocr
import re
from PIL import Image
import numpy as np
import pandas as pd
from io import BytesIO

st.set_page_config(page_title="Container Linker", layout="wide")
st.title("🧩 Máy Ghép Mã Container Tự Động")
st.write("Tải lên một hoặc nhiều ảnh, ứng dụng sẽ tự động tìm, ghép mã và cho phép xuất kết quả ra file Excel.")

@st.cache_resource
def load_model():
    # Chỉ cần tiếng Anh để tối ưu tốc độ
    return easyocr.Reader(['en'])

def to_excel(df):
    """Chuyển đổi DataFrame thành file Excel trong bộ nhớ."""
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Kết quả OCR')
    processed_data = output.getvalue()
    return processed_data

reader = load_model()

def find_text_directly_below(anchor_bbox, all_results, anchor_text):
    """
    Finds the text line positioned directly below an anchor bounding box.
    Filters out candidates that are likely part of the container number itself.
    """
    anchor_bottom_y = max(anchor_bbox[2][1], anchor_bbox[3][1])
    anchor_left_x = anchor_bbox[0][0]
    anchor_right_x = anchor_bbox[1][0]
    
    candidates = []
    for bbox, text, _ in all_results:
        # Don't compare the anchor with itself
        if text == anchor_text:
            continue
        
        # Simple filter to avoid picking up the container's own digits if they are in a separate box
        if re.fullmatch(r'\d{6,7}', text.replace(" ", "")):
            continue

        candidate_top_y = min(bbox[0][1], bbox[1][1])
        candidate_left_x = bbox[0][0]
        candidate_right_x = bbox[1][0]
        
        # A candidate must have some horizontal overlap with the anchor
        has_overlap = max(anchor_left_x, candidate_left_x) < min(anchor_right_x, candidate_right_x)
        vertical_distance = candidate_top_y - anchor_bottom_y
        
        if has_overlap and vertical_distance >= 0:
            candidates.append((vertical_distance, text))
            
    if not candidates:
        return None
        
    candidates.sort(key=lambda x: x[0])
    return candidates[0][1]

def join_container_parts(text_list):
    # 1. Làm sạch và gom tất cả text thành một chuỗi dài
    full_blob = "".join(text_list).upper().replace(" ", "")
    
    # 2. Tìm tất cả các cụm khớp định dạng: 4 chữ + 6 hoặc 7 số
    # Pattern này linh hoạt hơn để bắt được cả trường hợp mất số cuối
    pattern = r'([A-Z]{4})(\d{6,7})'
    matches = re.findall(pattern, full_blob)
    
    results = []
    for m in matches:
        prefix = m[0]
        digits = m[1]
        combined = prefix + digits
        results.append(combined)
    return results

tab1, tab2 = st.tabs(["📂 Tải ảnh (PC/Upload)", "📸 Chụp ảnh (Mobile)"])

with tab1:
    uploaded_files = st.file_uploader(
        "Tải ảnh container (mặt hông hoặc cửa sau)", 
        type=["jpg", "png", "jpeg"], 
        accept_multiple_files=True
    )

    if uploaded_files:
        if st.button("🚀 Quét và Ghép Mã cho tất cả ảnh"):
            all_results_for_excel = []
            
            # Thêm hiệu ứng xử lý
            st.markdown("---")
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            for i, uploaded_file in enumerate(uploaded_files):
                status_text.text(f"⏳ Đang xử lý ảnh {i+1}/{len(uploaded_files)}: {uploaded_file.name}...")
                
                image = Image.open(uploaded_file)
                img_array = np.array(image)
                
                # Xử lý OCR
                ocr_results = reader.readtext(img_array)
                raw_texts = [res[1] for res in ocr_results]
                final_codes = join_container_parts(raw_texts)
                
                # Hiển thị kết quả trong một expander riêng cho mỗi ảnh
                with st.expander(f"✅ Kết quả cho ảnh: {uploaded_file.name}", expanded=True):
                    col1, col2 = st.columns([1, 2])
                    
                    with col1:
                        # Hiển thị ảnh gốc nhỏ hơn
                        st.image(image, caption='Ảnh gốc', width=300)
                    
                    with col2:
                        st.subheader("📍 Kết quả trích xuất:")
                        if not final_codes:
                            st.error("Không tìm thấy sự kết hợp nào giữa 4 chữ và 6-7 số trong ảnh này.")
                            all_results_for_excel.append({"Tên File": uploaded_file.name, "Mã Container (Thô)": "Không tìm thấy", "Mã Container (Định dạng)": "N/A", "Dòng thứ 2": "N/A"})
                        else:
                            for code in final_codes:
                                formatted = ""
                                if len(code) == 11:
                                    formatted = f"{code[:4]} {code[4:10]} [{code[10]}]"
                                    st.success(f"Dòng mã chuẩn: **{formatted}**")
                                    st.code(code)
                                else:
                                    st.warning(f"Mã có thể chưa đủ 11 ký tự: {code}")
                                
                                prefix = code[:4]
                                anchor_result = next((res for res in ocr_results if res[1].upper().replace(" ", "") == prefix), None)
                                
                                line_2_text = None
                                if anchor_result:
                                    line_2_text = find_text_directly_below(anchor_result[0], ocr_results, anchor_result[1])
                                    if line_2_text:
                                        st.info(f"Dòng thứ 2 dưới mã: **{line_2_text}**")
                                
                                all_results_for_excel.append({
                                    "Tên File": uploaded_file.name,
                                    "Mã Container (Thô)": code,
                                    "Mã Container (Định dạng)": formatted if formatted else code,
                                    "Dòng thứ 2": line_2_text if line_2_text else "Không tìm thấy"
                                })

                        # Giữ lại phần kiểm tra dữ liệu cho mỗi ảnh
                        st.markdown("---")
                        st.write("### 🔍 Kiểm tra dữ liệu (Dòng 2 & 25)")
                        if len(raw_texts) >= 2:
                            st.success(f"Dòng 2: **{raw_texts[1]}**") # Sửa lại chỉ số
                        else:
                            st.warning("Dòng 2: Không có dữ liệu")
                        if len(raw_texts) >= 25:
                            st.success(f"Dòng 25: **{raw_texts[24]}**") # Sửa lại chỉ số
                        else:
                            st.warning("Dòng 25: Không có dữ liệu")
                        with st.expander("Xem dữ liệu thô AI đọc được"):
                            st.write(raw_texts)
                
                progress_bar.progress((i + 1) / len(uploaded_files))
            
            status_text.success(f"🎉 Hoàn tất! Đã xử lý {len(uploaded_files)} ảnh.")
            st.balloons()
            
            # Thêm nút tải xuống Excel sau khi xử lý xong
            if all_results_for_excel:
                st.markdown("---")
                st.subheader("📥 Tải xuống toàn bộ kết quả")
                df = pd.DataFrame(all_results_for_excel)
                
                # Sắp xếp lại các cột cho dễ đọc
                df = df[["Tên File", "Mã Container (Định dạng)", "Dòng thứ 2", "Mã Container (Thô)"]]
                
                excel_data = to_excel(df)
                st.download_button(
                    label="Tải file Excel",
                    data=excel_data,
                    file_name="ket_qua_ocr_container.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

with tab2:
    st.write("### 📸 Chụp & Tải ảnh (Mobile)")
    st.info("Sử dụng camera hoặc tải ảnh từ thư viện. Khi chụp, bạn có thể chọn camera trước/sau trên điện thoại.")

    camera_image_file = st.camera_input("Nhấn để chụp ảnh")
    uploaded_image_file = st.file_uploader("... hoặc tải ảnh từ thư viện", type=["jpg", "png", "jpeg"], key="mobile_uploader")

    image_source = None
    if camera_image_file:
        image_source = camera_image_file
    elif uploaded_image_file:
        image_source = uploaded_image_file

    if image_source is not None:
        # Xử lý ngay lập tức khi có ảnh
        with st.spinner('Đang đọc mã container...'):
            # Chuyển đổi file ảnh
            image_cam = Image.open(image_source)
            img_array_cam = np.array(image_cam)

            # OCR
            ocr_results_cam = reader.readtext(img_array_cam)
            raw_texts_cam = [res[1] for res in ocr_results_cam]
            final_codes_cam = join_container_parts(raw_texts_cam)

        # Hiển thị kết quả tối giản cho mobile
        caption_text = "Ảnh vừa chụp" if camera_image_file else "Ảnh đã tải lên"
        st.image(image_cam, caption=caption_text, width=300)

        if final_codes_cam:
            for code in final_codes_cam:
                st.markdown("---")
                formatted = code
                if len(code) == 11:
                    formatted = f"{code[:4]} {code[4:10]} [{code[10]}]"

                st.success(f"📦 Mã Container: **{formatted}**")

                # Tìm dòng thứ 2
                prefix = code[:4]
                anchor_result = next((res for res in ocr_results_cam if res[1].upper().replace(" ", "") == prefix), None)
                if anchor_result:
                    line_2 = find_text_directly_below(anchor_result[0], ocr_results_cam, anchor_result[1])
                    if line_2:
                        st.info(f"📄 Dòng dưới: **{line_2}**")
                    else:
                        st.warning("Không tìm thấy dòng dưới.")
        else:
            st.error("❌ Không tìm thấy mã container nào.")
            st.caption("Thử chụp lại gần hơn hoặc rõ nét hơn.")

        with st.expander("Xem dữ liệu thô"):
             st.write(raw_texts_cam)